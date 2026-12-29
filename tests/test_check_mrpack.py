"""Unit tests for skills/fabcrash/scripts/check_mrpack.py."""

from __future__ import annotations

import json
import shutil
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent.parent / "skills" / "fabcrash" / "scripts"
sys.path.insert(0, str(SCRIPTS_DIR))

import check_mrpack  # noqa: E402


def valid_index() -> dict:
    return {
        "formatVersion": 1,
        "game": "minecraft",
        "versionId": "1.0.0",
        "name": "Example Pack",
        "dependencies": {"minecraft": "1.21.1", "fabric-loader": "0.16.10"},
        "files": [
            {
                "path": "mods/example.jar",
                "hashes": {"sha1": "a" * 40, "sha512": "b" * 128},
                "env": {"client": "required", "server": "optional"},
                "downloads": ["https://cdn.modrinth.com/data/abc/versions/1/example.jar"],
                "fileSize": 12345,
            }
        ],
    }


class TestCheckMrpack(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="test_check_mrpack_"))

    def tearDown(self) -> None:
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_valid_mrpack_archive(self) -> None:
        pack = self.tmp / "valid.mrpack"
        with zipfile.ZipFile(pack, "w") as zf:
            zf.writestr("modrinth.index.json", json.dumps(valid_index()))
            zf.writestr("overrides/options.txt", "gamma:1.0\n")
        _, errors, warnings = check_mrpack.validate_archive(pack)
        self.assertEqual(errors, [])
        self.assertEqual(warnings, [])

    def test_invalid_hashes_sizes_urls_and_env(self) -> None:
        idx = valid_index()
        idx["formatVersion"] = 2
        idx["game"] = "other"
        idx["files"][0]["fileSize"] = True
        idx["files"][0]["hashes"] = {"sha1": "short", "sha512": "bad"}
        idx["files"][0]["downloads"] = ["ftp://invalid.example/mod.jar"]
        idx["files"][0]["env"] = {"client": "maybe"}
        errors, _ = check_mrpack.validate_index(idx)
        self.assertGreaterEqual(len(errors), 6, errors)

    def test_http_warning(self) -> None:
        idx = valid_index()
        idx["files"][0]["downloads"] = ["http://example.com/example.jar"]
        errors, warnings = check_mrpack.validate_index(idx)
        self.assertEqual(errors, [])
        self.assertTrue(any("insecure http://" in w for w in warnings))

    def test_path_traversal_and_duplicate_paths(self) -> None:
        idx = valid_index()
        idx["files"].append(dict(idx["files"][0]))  # exact duplicate
        idx["files"].append(dict(idx["files"][0], path="../evil.jar"))
        idx["files"].append(dict(idx["files"][0], path="/etc/passwd"))
        idx["files"].append(dict(idx["files"][0], path="C:/windows/system32/a.jar"))
        idx["files"].append(dict(idx["files"][0], path="mods\\win.jar"))
        errors, _ = check_mrpack.validate_index(idx)
        self.assertGreaterEqual(len(errors), 5, errors)

    def test_archive_zip_slip_rejected(self) -> None:
        pack = self.tmp / "slip.mrpack"
        with zipfile.ZipFile(pack, "w") as zf:
            zf.writestr("modrinth.index.json", json.dumps(valid_index()))
            zf.writestr("overrides/../../evil.txt", "boom")
        _, errors, _ = check_mrpack.validate_archive(pack)
        self.assertTrue(any("unsafe path" in e for e in errors), errors)

    def test_archive_entry_limits_are_enforced(self) -> None:
        pack = self.tmp / "too-many.mrpack"
        with zipfile.ZipFile(pack, "w") as zf:
            zf.writestr("modrinth.index.json", json.dumps(valid_index()))
            zf.writestr("overrides/a.txt", "a")
        from unittest import mock
        with mock.patch.object(check_mrpack, "MAX_ARCHIVE_ENTRIES", 1):
            _, errors, _ = check_mrpack.validate_archive(pack)
        self.assertTrue(any("too many entries" in e for e in errors), errors)

    def test_missing_index_and_bad_json(self) -> None:
        pack = self.tmp / "empty.mrpack"
        with zipfile.ZipFile(pack, "w") as zf:
            zf.writestr("notes.txt", "hi")
        _, errors, _ = check_mrpack.validate_archive(pack)
        self.assertTrue(any("modrinth.index.json not found" in e for e in errors))

        bad = self.tmp / "bad.json"
        bad.write_text("{broken", encoding="utf-8")
        self.assertEqual(check_mrpack.main([str(bad)]), 1)

    def test_json_output(self) -> None:
        import io
        from contextlib import redirect_stdout

        pack = self.tmp / "valid.mrpack"
        with zipfile.ZipFile(pack, "w") as zf:
            zf.writestr("modrinth.index.json", json.dumps(valid_index()))
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = check_mrpack.main([str(pack), "--json"])
        self.assertEqual(rc, 0)
        data = json.loads(buf.getvalue())
        self.assertEqual(data["file_count"], 1)
        self.assertEqual(data["errors"], [])
        self.assertEqual(data["warnings"], [])

    def test_wrong_types_do_not_crash(self) -> None:
        bad_idx = {
            "formatVersion": {"v": 1},
            "game": 123,
            "versionId": 456,
            "name": ["pack"],
            "dependencies": ["minecraft"],
            "files": [
                {
                    "path": 123,
                    "fileSize": "100",
                    "hashes": ["sha1"],
                    "downloads": "https://cdn.modrinth.com/a.jar",
                    "env": ["client"],
                }
            ],
        }
        errors, warnings = check_mrpack.validate_index(bad_idx)
        self.assertGreaterEqual(len(errors), 7, errors)
        self.assertIsInstance(warnings, list)

    def test_untrusted_download_host_warning(self) -> None:
        idx = valid_index()
        idx["files"][0]["downloads"] = [
            "https://cdn.modrinth.com/data/abc/mod.jar",
            "https://github.com/owner/repo/releases/download/v1/mod.jar",
            "https://raw.githubusercontent.com/owner/repo/main/mod.jar",
            "https://gitlab.com/owner/repo/-/raw/main/mod.jar",
        ]
        errors, warnings = check_mrpack.validate_index(idx)
        self.assertEqual(errors, [])
        self.assertEqual(warnings, [])

        idx["files"][0]["downloads"] = ["https://unofficial-mirror.example.com/mod.jar"]
        errors, warnings = check_mrpack.validate_index(idx)
        self.assertEqual(errors, [])
        self.assertTrue(any("unofficial-mirror.example.com" in w for w in warnings), warnings)

    def test_env_list_and_object_are_validation_errors(self) -> None:
        idx = valid_index()
        idx["files"][0]["env"] = {"client": ["required"], "server": {"mode": "optional"}}
        errors, _ = check_mrpack.validate_index(idx)
        self.assertTrue(any("env.client" in e for e in errors), errors)
        self.assertTrue(any("env.server" in e for e in errors), errors)

    def test_case_insensitive_duplicate_archive_member_warns(self) -> None:
        pack = self.tmp / "ci_dup.mrpack"
        with zipfile.ZipFile(pack, "w") as zf:
            zf.writestr("modrinth.index.json", json.dumps(valid_index()))
            zf.writestr("overrides/config/Mod.json", "{}")
            zf.writestr("overrides/config/mod.json", "{}")
        _, errors, warnings = check_mrpack.validate_archive(pack)
        self.assertEqual(errors, [], errors)
        self.assertTrue(any("case-insensitive" in w for w in warnings), warnings)

    def test_spoofed_large_index_actual_bytes_rejected(self) -> None:
        from unittest import mock

        pack = self.tmp / "big_index.mrpack"
        payload = json.dumps(valid_index())
        with zipfile.ZipFile(pack, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            zf.writestr("modrinth.index.json", payload)
        with mock.patch.object(check_mrpack, "MAX_INDEX_BYTES", 10):
            _, errors, _ = check_mrpack.validate_archive(pack)
        self.assertTrue(any("exceeds" in e for e in errors), errors)


if __name__ == "__main__":
    unittest.main()
