"""Unit tests for skills/fabcrash/scripts/audit_mods.py."""

from __future__ import annotations

import io
import json
import struct
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent.parent / "skills" / "fabcrash" / "scripts"
sys.path.insert(0, str(SCRIPTS_DIR))

import audit_mods  # noqa: E402


def make_jar(path: Path, metadata: object | None, extra_files: dict[str, bytes] | None = None) -> None:
    with zipfile.ZipFile(path, "w") as zf:
        if metadata is not None:
            zf.writestr("fabric.mod.json", json.dumps(metadata))
        for name, data in (extra_files or {}).items():
            zf.writestr(name, data)


def make_nested_jar_bytes(metadata: dict) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("fabric.mod.json", json.dumps(metadata))
    return buf.getvalue()


def make_minimal_class_bytes(utf8_entries: list[str]) -> bytes:
    """Build a minimal JVM .class header containing CONSTANT_Utf8 entries."""
    out = bytearray(b"\xca\xfe\xba\xbe\x00\x00\x00\x3d")  # magic + minor/major (Java 17)
    out.extend(struct.pack(">H", len(utf8_entries) + 1))
    for entry in utf8_entries:
        encoded = entry.encode("utf-8")
        out.append(1)  # CONSTANT_Utf8
        out.extend(struct.pack(">H", len(encoded)))
        out.extend(encoded)
    return bytes(out)


class TestVersionConstraints(unittest.TestCase):
    def test_exact_and_ranges(self) -> None:
        self.assertTrue(audit_mods.match_constraint("1.21.1", "1.21.1"))
        self.assertTrue(audit_mods.match_constraint("1.21.1", "=1.21.1"))
        self.assertFalse(audit_mods.match_constraint("1.21.0", "1.21.1"))
        self.assertTrue(audit_mods.match_constraint("1.21.1", ">=1.21.0 <1.21.2"))
        self.assertTrue(audit_mods.match_constraint("1.21.1", ">=1.21.0 <=1.21.1"))
        self.assertFalse(audit_mods.match_constraint("1.21.2", ">=1.21.0 <1.21.2"))
        # Fabric Loader 0.12+ rejects whitespace between operator and version (issue #616).
        self.assertIsNone(audit_mods.match_constraint("1.21.1", ">= 1.21.0 <= 1.21.1"))

    def test_wildcards_tilde_caret(self) -> None:
        self.assertTrue(audit_mods.match_constraint("1.21.4", "1.21.x"))
        self.assertTrue(audit_mods.match_constraint("1.21.0-rc.1", "1.21.x"))
        self.assertFalse(audit_mods.match_constraint("1.22.0-rc.1", "1.21.x"))
        self.assertFalse(audit_mods.match_constraint("1.20.6", "1.21.x"))
        self.assertTrue(audit_mods.match_constraint("1.21.4", "1.21.*"))
        self.assertTrue(audit_mods.match_constraint("1.21.4", "1.21.x.x"))
        self.assertTrue(audit_mods.match_constraint("1.21.4", "*"))
        # Official Fabric spec: ~a.b.c -> >=a.b.c <a.(b+1).0-
        self.assertTrue(audit_mods.match_constraint("1.21.3", "~1.21.1"))
        self.assertFalse(audit_mods.match_constraint("1.22.0-alpha.1", "~1.21.1"))
        self.assertFalse(audit_mods.match_constraint("1.22.0", "~1.21.1"))
        # Official Fabric spec: ^a.b.c -> >=a.b.c <(a+1).0.0- (no 0.x special case).
        self.assertTrue(audit_mods.match_constraint("1.25.0", "^1.21.1"))
        self.assertFalse(audit_mods.match_constraint("2.0.0-alpha.1", "^1.21.1"))
        self.assertFalse(audit_mods.match_constraint("2.0.0", "^1.21.1"))
        self.assertTrue(audit_mods.match_constraint("0.2.5", "^0.2.1"))
        self.assertTrue(audit_mods.match_constraint("0.5.0", "^0.2.1"))
        self.assertFalse(audit_mods.match_constraint("1.0.0-alpha.1", "^0.2.1"))

    def test_or_array_and_prerelease(self) -> None:
        self.assertTrue(audit_mods.match_constraint("1.20.1", ["1.20.1", ">=1.21.0 <1.21.2"]))
        self.assertFalse(audit_mods.match_constraint("1.20.4", ["1.20.1", ">=1.21.0 <1.21.2"]))
        self.assertTrue(audit_mods.match_constraint("1.21.0", ">=1.21.0-rc.1"))
        self.assertFalse(audit_mods.match_constraint("1.21.0-beta.1", ">=1.21.0"))
        self.assertTrue(audit_mods.match_constraint("1.21.0-beta.2", ">1.21.0-beta.1"))
        # Empty pre-release (e.g. 1.2-) is earliest possible pre-release.
        self.assertTrue(audit_mods.match_constraint("1.2.0-alpha.1", ">=1.2-"))
        self.assertTrue(audit_mods.match_constraint("1.2.0-alpha.1", ">1.2-"))
        self.assertFalse(audit_mods.match_constraint("1.1.9", ">=1.2-"))

    def test_unknown_syntax(self) -> None:
        self.assertIsNone(audit_mods.match_constraint("1.21.1", "???"))
        self.assertIsNone(audit_mods.match_constraint("custom-build", ">=1.0.0"))
        self.assertIsNone(audit_mods.match_constraint("1.21.1", []))
        self.assertIsNone(audit_mods.match_constraint("1.21.1", "1.x.2"))
        self.assertIsNone(audit_mods.match_constraint("1.21.1", ">=1.21.x"))


class TestAuditMods(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="test_audit_mods_"))

    def tearDown(self) -> None:
        import shutil
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_clean_pack_with_mc_version_and_jij(self) -> None:
        nested = make_nested_jar_bytes({"schemaVersion": 1, "id": "fabric-api-base", "version": "0.4.42"})
        make_jar(
            self.tmp / "fabric-api.jar",
            {"schemaVersion": 1, "id": "fabric-api", "version": "0.100.0", "depends": {"minecraft": "~1.21.0"}},
            extra_files={"META-INF/jars/fabric-api-base.jar": nested},
        )
        make_jar(
            self.tmp / "mod_a.jar",
            {
                "schemaVersion": 1,
                "id": "mod_a",
                "version": "1.2.0",
                "depends": {"minecraft": ">=1.21.0 <1.22.0", "fabric-api-base": ">=0.4.0"},
                "recommends": {"optional_mod": "*"},
            },
        )
        errors, warnings, mod_count, msgs = audit_mods.audit_mods_dir(self.tmp, mc_version="1.21.1")
        self.assertEqual(errors, 0, msgs)
        self.assertEqual(warnings, 0, msgs)
        self.assertEqual(mod_count, 2)
        self.assertTrue(any("recommends optional 'optional_mod'" in m for m in msgs))

    def test_mc_incompatible_and_unknown(self) -> None:
        make_jar(
            self.tmp / "old.jar",
            {"schemaVersion": 1, "id": "old_mod", "version": "1.0.0", "depends": {"minecraft": "1.20.1"}},
        )
        make_jar(
            self.tmp / "weird.jar",
            {"schemaVersion": 1, "id": "weird_mod", "version": "1.0.0", "depends": {"minecraft": "invalid??"}},
        )
        errors, warnings, _, msgs = audit_mods.audit_mods_dir(self.tmp, mc_version="1.21.1")
        self.assertEqual(errors, 1)
        self.assertEqual(warnings, 1)
        self.assertTrue(any("[MC_INCOMPATIBLE]" in m for m in msgs))
        self.assertTrue(any("[MC_UNKNOWN]" in m for m in msgs))

    def test_breaks_respects_version_constraint(self) -> None:
        # Mod A breaks mod_b <1.0.0, but mod_b 2.0.0 is installed -> NO false conflict!
        make_jar(
            self.tmp / "a.jar",
            {"schemaVersion": 1, "id": "mod_a", "version": "1.0.0", "breaks": {"mod_b": "<1.0.0"}},
        )
        make_jar(
            self.tmp / "b.jar",
            {"schemaVersion": 1, "id": "mod_b", "version": "2.0.0"},
        )
        errors, warnings, _, msgs = audit_mods.audit_mods_dir(self.tmp)
        self.assertEqual(errors, 0, msgs)
        self.assertEqual(warnings, 0, msgs)

        # Now add mod_c breaking mod_b >=1.5.0 -> SHOULD error!
        make_jar(
            self.tmp / "c.jar",
            {"schemaVersion": 1, "id": "mod_c", "version": "1.0.0", "breaks": {"mod_b": ">=1.5.0"}},
        )
        errors, _, _, msgs = audit_mods.audit_mods_dir(self.tmp)
        self.assertEqual(errors, 1, msgs)
        self.assertTrue(any("[BREAKS]" in m and "mod_c" in m for m in msgs))

    def test_conflicts_is_warning_and_provides_works(self) -> None:
        make_jar(
            self.tmp / "sodium_fork.jar",
            {"schemaVersion": 1, "id": "sodium-fork", "version": "0.5.8", "provides": ["sodium"]},
        )
        make_jar(
            self.tmp / "b.jar",
            {"schemaVersion": 1, "id": "mod_b", "version": "1.0.0", "conflicts": {"sodium": "<0.6.0"}},
        )
        errors, warnings, _, msgs = audit_mods.audit_mods_dir(self.tmp)
        self.assertEqual(errors, 0, msgs)
        self.assertEqual(warnings, 1, msgs)
        self.assertTrue(any("[CONFLICTS]" in m for m in msgs))

    def test_duplicate_missing_dep_and_corrupt_jar(self) -> None:
        make_jar(self.tmp / "dup1.jar", {"schemaVersion": 1, "id": "dup", "version": "1.0.0"})
        make_jar(self.tmp / "dup2.jar", {"schemaVersion": 1, "id": "dup", "version": "1.1.0"})
        make_jar(
            self.tmp / "dep.jar",
            {"schemaVersion": 1, "id": "need_dep", "version": "1.0.0", "depends": {"absent_lib": "*"}},
        )
        (self.tmp / "corrupt.jar").write_bytes(b"not a zip file")
        make_jar(self.tmp / "bad_json.jar", ["not", "an", "object"])

        errors, _, _, msgs = audit_mods.audit_mods_dir(self.tmp)
        self.assertGreaterEqual(errors, 4, msgs)
        self.assertTrue(any("[DUPLICATE]" in m for m in msgs))
        self.assertTrue(any("[MISSING_DEP]" in m for m in msgs))
        self.assertTrue(any("corrupt.jar" in m for m in msgs))
        self.assertTrue(any("bad_json.jar" in m for m in msgs))

    def test_constant_pool_bounds_and_intermediary(self) -> None:
        # Truncated UTF-8 length should not crash.
        truncated = b"\xca\xfe\xba\xbe\x00\x00\x00\x3d\x00\x02\x01\x00\x50abc"
        self.assertEqual(audit_mods.extract_class_utf8_strings(truncated), [])

        mappings_jar = self.tmp / "intermediary.jar"
        with zipfile.ZipFile(mappings_jar, "w") as zf:
            zf.writestr("mappings/mappings.tiny", "tiny\t2\t0\tofficial\tintermediary\nc\ta\tnet/minecraft/class_123\n")

        mods_dir = self.tmp / "mods_sub"
        mods_dir.mkdir()
        cls_bytes = make_minimal_class_bytes(["net/minecraft/class_123", "net/minecraft/class_999"])
        make_jar(
            mods_dir / "x.jar",
            {"schemaVersion": 1, "id": "mod_x", "version": "1.0.0"},
            extra_files={"com/example/Test.class": cls_bytes},
        )
        errors, warnings, _, msgs = audit_mods.audit_mods_dir(mods_dir, intermediary_path=mappings_jar)
        self.assertEqual(errors, 0, msgs)  # Heuristic warning, not hard error!
        self.assertEqual(warnings, 1, msgs)
        self.assertTrue(any("class_999" in m and "class_123" not in m for m in msgs))

    def test_suspicious_indicators_do_not_claim_malware(self) -> None:
        make_jar(
            self.tmp / "ind.jar",
            {"schemaVersion": 1, "id": "ind", "version": "1.0.0"},
            extra_files={
                "com/example/DiscordWebhook.class": b"",
                "com/example/FeaturedServer.class": b"",
            },
        )
        errors, warnings, _, msgs = audit_mods.audit_mods_dir(self.tmp)
        self.assertEqual(errors, 0, msgs)
        self.assertGreaterEqual(warnings, 2, msgs)
        self.assertTrue(any("[INDICATOR:HIGH]" in m and "NOT proof of malware" in m for m in msgs))
        self.assertTrue(any("[INDICATOR:LOW]" in m for m in msgs))

    def test_corrupted_and_empty_intermediary_jar(self) -> None:
        corrupt = self.tmp / "corrupt_intermediary.jar"
        corrupt.write_bytes(b"not a zip archive")
        mods_dir = self.tmp / "mods_empty"
        mods_dir.mkdir()
        make_jar(mods_dir / "a.jar", {"schemaVersion": 1, "id": "mod_a", "version": "1.0.0"})

        errors, warnings, _, msgs = audit_mods.audit_mods_dir(mods_dir, intermediary_path=corrupt)
        self.assertEqual(errors, 0, msgs)
        self.assertEqual(warnings, 1, msgs)
        self.assertTrue(any("[INTERMEDIARY_UNKNOWN]" in m for m in msgs))

        empty_map = self.tmp / "empty_intermediary.jar"
        with zipfile.ZipFile(empty_map, "w") as zf:
            zf.writestr("README.txt", "no mappings here")
        errors, warnings, _, msgs = audit_mods.audit_mods_dir(mods_dir, intermediary_path=empty_map)
        self.assertEqual(errors, 0, msgs)
        self.assertEqual(warnings, 1, msgs)
        self.assertTrue(any("[INTERMEDIARY_UNKNOWN]" in m for m in msgs))

    def test_build_metadata_with_x_not_treated_as_wildcard(self) -> None:
        self.assertTrue(audit_mods.match_constraint("1.0.0+fix", ">=1.0.0+fix"))
        self.assertTrue(audit_mods.match_constraint("1.2.0", ">=1.0.0+fix"))
        self.assertFalse(audit_mods.match_constraint("0.9.0", ">=1.0.0+fix"))
        self.assertTrue(audit_mods.match_constraint("1.0.0", ">=1.0.0-alpha.xfix"))

    def test_recursive_nested_jars_depth_limited(self) -> None:
        # Level 2 nested jar: outer.jar -> mid.jar -> deep_lib.jar
        deep = make_nested_jar_bytes({"schemaVersion": 1, "id": "deep_lib", "version": "1.2.0"})
        mid_buf = io.BytesIO()
        with zipfile.ZipFile(mid_buf, "w") as zf:
            zf.writestr("fabric.mod.json", json.dumps({"schemaVersion": 1, "id": "mid_lib", "version": "1.0.0"}))
            zf.writestr("META-INF/jars/deep_lib.jar", deep)
        make_jar(
            self.tmp / "outer.jar",
            {"schemaVersion": 1, "id": "outer_mod", "version": "1.0.0"},
            extra_files={"META-INF/jars/mid.jar": mid_buf.getvalue()},
        )
        make_jar(
            self.tmp / "consumer.jar",
            {"schemaVersion": 1, "id": "consumer", "version": "1.0.0", "depends": {"deep_lib": ">=1.0.0"}},
        )
        errors, _, _, msgs = audit_mods.audit_mods_dir(self.tmp)
        self.assertEqual(errors, 0, msgs)

    def test_errors_only_omits_info_lines(self) -> None:
        import io as _io
        from contextlib import redirect_stdout

        make_jar(
            self.tmp / "a.jar",
            {
                "schemaVersion": 1,
                "id": "mod_a",
                "version": "1.0.0",
                "recommends": {"optional_mod": "*"},
            },
        )
        (self.tmp / "plain_lib.jar").write_bytes(make_nested_jar_bytes({"id": "unused"}))
        with zipfile.ZipFile(self.tmp / "plain_lib.jar", "w") as zf:
            zf.writestr("com/example/Lib.class", b"")

        buf = _io.StringIO()
        with redirect_stdout(buf):
            rc = audit_mods.main([str(self.tmp), "--errors-only", "--json"])
        self.assertEqual(rc, 0)
        data = json.loads(buf.getvalue())
        self.assertEqual(data["messages"], [], data["messages"])

    def test_java_and_loader_version_constraints(self) -> None:
        make_jar(
            self.tmp / "modern.jar",
            {
                "schemaVersion": 1,
                "id": "modern_mod",
                "version": "1.0.0",
                "depends": {"java": ">=21", "fabricloader": ">=0.16.0"},
                "breaks": {"fabricloader": "<0.15.0"},
            },
        )
        errors, _, _, msgs = audit_mods.audit_mods_dir(
            self.tmp,
            java_version="17",
            loader_version="0.14.25",
        )
        self.assertEqual(errors, 3, msgs)
        self.assertTrue(any("[JAVA_INCOMPATIBLE]" in m for m in msgs), msgs)
        self.assertTrue(any("[LOADER_INCOMPATIBLE]" in m for m in msgs), msgs)
        self.assertTrue(any("[BREAKS]" in m and "fabricloader" in m for m in msgs), msgs)

        errors_ok, _, _, msgs_ok = audit_mods.audit_mods_dir(
            self.tmp,
            java_version="21.0.4",
            loader_version="0.16.10",
        )
        self.assertEqual(errors_ok, 0, msgs_ok)

    def test_archive_resource_limits_are_enforced(self) -> None:
        jar = self.tmp / "too-many.jar"
        make_jar(
            jar,
            {"schemaVersion": 1, "id": "too_many", "version": "1.0.0"},
            {"extra.txt": b"x"},
        )
        from unittest import mock
        with mock.patch.object(audit_mods, "MAX_JAR_ENTRIES", 1):
            errors, _, _, messages = audit_mods.audit_mods_dir(self.tmp)
        self.assertGreaterEqual(errors, 1)
        self.assertTrue(any("too many entries" in m for m in messages), messages)

    def test_encrypted_and_corrupted_zlib_jar_continues(self) -> None:
        # 1. Encrypted jar entry (flag bit 0x1 -> zipfile raises RuntimeError on read)
        enc_path = self.tmp / "encrypted.jar"
        with zipfile.ZipFile(enc_path, "w") as zf:
            zf.writestr("fabric.mod.json", '{"schemaVersion":1,"id":"enc","version":"1.0.0"}')
        raw = bytearray(enc_path.read_bytes())
        # Set general purpose bit flag 0x01 in local file header (offset 6) and central directory
        raw[6] |= 0x01
        cd_pos = raw.find(b"PK\x01\x02")
        if cd_pos != -1:
            raw[cd_pos + 8] |= 0x01
        enc_path.write_bytes(bytes(raw))

        # 2. Corrupted deflate stream (zlib.error)
        bad_zlib = self.tmp / "bad_zlib.jar"
        with zipfile.ZipFile(bad_zlib, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            zf.writestr("fabric.mod.json", '{"schemaVersion":1,"id":"z","version":"1.0.0"}' * 5)
        zraw = bytearray(bad_zlib.read_bytes())
        # Corrupt compressed payload bytes right after local header + filename
        name_len = int.from_bytes(zraw[26:28], "little")
        extra_len = int.from_bytes(zraw[28:30], "little")
        data_start = 30 + name_len + extra_len
        for i in range(data_start, min(data_start + 12, len(zraw))):
            zraw[i] ^= 0xFF
        bad_zlib.write_bytes(bytes(zraw))

        # 3. Valid jar that must still be audited
        make_jar(self.tmp / "good.jar", {"schemaVersion": 1, "id": "good_mod", "version": "1.0.0"})

        errors, _, mod_count, msgs = audit_mods.audit_mods_dir(self.tmp)
        self.assertEqual(mod_count, 1, msgs)
        self.assertEqual(errors, 2, msgs)
        self.assertTrue(any("encrypted.jar" in m and m.startswith("[ERROR]") for m in msgs), msgs)
        self.assertTrue(any("bad_zlib.jar" in m and m.startswith("[ERROR]") for m in msgs), msgs)

    def test_info_messages_do_not_increment_warnings_or_fail_strict(self) -> None:
        lib_jar = self.tmp / "plain_lib.jar"
        with zipfile.ZipFile(lib_jar, "w") as zf:
            zf.writestr("com/example/Lib.class", b"\xca\xfe\xba\xbe")
        errors, warnings, mod_count, msgs = audit_mods.audit_mods_dir(self.tmp)
        self.assertEqual(errors, 0)
        self.assertEqual(warnings, 0, msgs)
        self.assertEqual(mod_count, 0)
        self.assertTrue(any(m.startswith("[INFO]") for m in msgs), msgs)
        self.assertEqual(audit_mods.main([str(self.tmp), "--strict", "--json"]), 0)

    def test_runtime_breaks_conflicts_unknown_constraint_reported(self) -> None:
        make_jar(
            self.tmp / "weird.jar",
            {
                "schemaVersion": 1,
                "id": "weird_mod",
                "version": "1.0.0",
                "breaks": {"minecraft": "not-a-valid-constraint"},
                "conflicts": {"java": "also-invalid"},
            },
        )
        errors, warnings, _, msgs = audit_mods.audit_mods_dir(
            self.tmp, mc_version="1.21.1", java_version="21"
        )
        self.assertEqual(errors, 0, msgs)
        self.assertEqual(warnings, 2, msgs)
        self.assertTrue(any(m.startswith("[BREAKS_UNKNOWN]") for m in msgs), msgs)
        self.assertTrue(any(m.startswith("[CONFLICTS_UNKNOWN]") for m in msgs), msgs)

    def test_read_zip_member_limited_enforces_actual_bytes(self) -> None:
        import io
        from unittest import mock

        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            zf.writestr("fabric.mod.json", '{"schemaVersion":1,"id":"big","version":"1.0.0"}')
        buf.seek(0)
        with zipfile.ZipFile(buf, "r") as zf:
            info = zf.getinfo("fabric.mod.json")
            with mock.patch.object(info, "file_size", 1):
                with mock.patch.object(zf, "open", return_value=io.BytesIO(b"x" * 101)):
                    with self.assertRaises(ValueError):
                        audit_mods._read_zip_member_limited(zf, info, 100, "fabric.mod.json")


if __name__ == "__main__":
    unittest.main()
