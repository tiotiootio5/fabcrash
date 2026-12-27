"""Unit tests for skills/fabcrash/scripts/parse_log.py."""

from __future__ import annotations

import shutil
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent.parent / "skills" / "fabcrash" / "scripts"
sys.path.insert(0, str(SCRIPTS_DIR))

import parse_log  # noqa: E402


class TestParseLog(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="test_parse_log_"))

    def tearDown(self) -> None:
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_classifies_dependency_mixin_api_and_dedups(self) -> None:
        log = self.tmp / "latest.log"
        log.write_text(
            "[12:00:00] [main/INFO]: Starting Minecraft 1.21.1\n"
            "[12:00:01] [main/ERROR]: Incompatible mods found!\n"
            "[12:00:02] [main/ERROR]: Same error line\n"
            "[12:00:03] [main/ERROR]: Same error line\n"
            "[12:00:04] [main/ERROR]: Same error line\n"
            "Caused by: java.lang.NoSuchMethodError: net.minecraft.class_123.method_456\n"
            "  at com.example.ModA.init(ModA.java:10)\n"
            "org.spongepowered.asm.mixin.throwables.MixinApplyError: mod_b.mixins.json\n"
            "java.lang.NoClassDefFoundError: com/example/Missing\n"
            "java.lang.NoSuchFieldError: field_789\n",
            encoding="utf-8",
        )
        res = parse_log.parse_log_file(log, tail=3, max_hits=50, context_lines=1)
        self.assertEqual(res["total_lines"], 10)
        self.assertIn("DEPENDENCY_ERROR", res["category_counts"])
        self.assertIn("API_MISMATCH", res["category_counts"])
        self.assertIn("MIXIN_FAILURE", res["category_counts"])
        self.assertEqual(res["dedup_counts"]["[main/ERROR]: Same error line"], 3)

        assessment = parse_log.build_assessment(res)
        self.assertTrue(len(assessment["confirmed"]) >= 3)
        self.assertTrue(len(assessment["probable"]) >= 3)
        self.assertTrue(any("last mod mentioned" in s for s in assessment["unknown"]))

    def test_hs_err_and_oom(self) -> None:
        hs = self.tmp / "hs_err_pid4242.log"
        hs.write_text(
            "# A fatal error has been detected by the Java Runtime Environment:\n"
            "# SIGSEGV (0xb) at pc=0x0\n"
            "Problematic frame:\n"
            "C  [libGL.so+0x1234]\n",
            encoding="utf-8",
        )
        res = parse_log.parse_log_file(hs)
        self.assertTrue(res["is_hs_err"])
        self.assertIn("NATIVE_JVM_CRASH", res["category_counts"])

        oom = self.tmp / "oom.log"
        oom.write_text("java.lang.OutOfMemoryError: Java heap space\n", encoding="utf-8")
        res_oom = parse_log.parse_log_file(oom)
        self.assertIn("OUT_OF_MEMORY", res_oom["category_counts"])

    def test_silent_exit_and_invalid_utf8(self) -> None:
        log = self.tmp / "latest.log"
        log.write_bytes(b"[12:00:00] [main/INFO]: Loading mods \xff\xfe\n[12:00:01] [main/INFO]: Doing init\n")
        res = parse_log.parse_log_file(log)
        self.assertTrue(res["possible_silent_exit"])
        self.assertEqual(res["total_lines"], 2)

        # Normal shutdown should NOT trigger silent exit.
        clean = self.tmp / "clean.log"
        clean.write_text("[12:00:00] [main/INFO]: Stopping!\n", encoding="utf-8")
        clean_latest = self.tmp / "sub" / "latest.log"
        clean_latest.parent.mkdir()
        clean_latest.write_text("[12:00:00] [main/INFO]: Stopping!\n", encoding="utf-8")
        self.assertFalse(parse_log.parse_log_file(clean_latest)["possible_silent_exit"])

    def test_vulkan_drivers_and_json_output(self) -> None:
        import io
        import json
        from contextlib import redirect_stdout

        hs = self.tmp / "hs_err_pid9999.log"
        hs.write_text(
            "Problematic frame:\n"
            "C  [igvk64.dll+0x4242]\n"
            "Failed inside vkCreateDevice\n",
            encoding="utf-8",
        )
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = parse_log.main([str(hs), "--json"])
        self.assertEqual(rc, 0)
        data = json.loads(buf.getvalue())
        self.assertTrue(data["is_hs_err"])
        self.assertIn("NATIVE_JVM_CRASH", data["category_counts"])
        self.assertGreaterEqual(data["category_counts"]["NATIVE_JVM_CRASH"], 2)

    def test_priority_preserved_under_max_hits_and_max_chars(self) -> None:
        import io
        import json
        from contextlib import redirect_stdout

        lines = [f"[12:00:{i % 60:02d}] [main/ERROR]: Noise error number {i}" for i in range(40)]
        lines.append("org.spongepowered.asm.mixin.throwables.MixinApplyError: sodium.mixins.json failed")
        lines.append("Caused by: java.lang.NoSuchMethodError: net.minecraft.class_123.method_999")
        log = self.tmp / "flood.log"
        log.write_text("\n".join(lines) + "\n", encoding="utf-8")

        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = parse_log.main([str(log), "--max-hits", "6", "--max-chars", "1050", "--json"])
        self.assertEqual(rc, 0)
        raw = buf.getvalue().strip()
        self.assertLessEqual(len(raw), 1050, raw)
        data = json.loads(raw)
        texts = "\n".join(item["text"] for item in data["selected"])
        self.assertIn("MixinApplyError", texts)
        self.assertIn("Caused by:", texts)

    def test_native_lib_in_info_line_not_crash(self) -> None:
        log = self.tmp / "latest.log"
        log.write_text(
            "[12:00:00] [main/INFO]: Loaded libopenal.so successfully\n"
            "[12:00:01] [main/INFO]: Using libGL.so and libglfw.so and libvulkan.so\n"
            "[12:00:02] [main/INFO]: Stopping!\n",
            encoding="utf-8",
        )
        res = parse_log.parse_log_file(log)
        self.assertNotIn("NATIVE_JVM_CRASH", res["category_counts"])

    def test_detects_class_version_cnf_and_mixin_variants(self) -> None:
        log = self.tmp / "latest.log"
        log.write_text(
            "java.lang.UnsupportedClassVersionError: com/example/Mod has been compiled by a more recent version of the Java Runtime (class file version 65.0)\n"
            "java.lang.ClassNotFoundException: net.minecraft.class_9999\n"
            "org.spongepowered.asm.mixin.transformer.throwables.InvalidMixinException: @Shadow field not found\n"
            "Mixin apply for mod sodium failed sodium.mixins.json:WorldRendererMixin\n",
            encoding="utf-8",
        )
        res = parse_log.parse_log_file(log)
        self.assertEqual(res["category_counts"].get("API_MISMATCH"), 2)
        self.assertEqual(res["category_counts"].get("MIXIN_FAILURE"), 2)

    def test_tail_zero_does_not_trigger_false_silent_exit(self) -> None:
        log = self.tmp / "latest.log"
        log.write_text(
            "[12:00:00] [main/INFO]: Starting Minecraft 1.21.1\n"
            "[12:00:05] [main/INFO]: Stopping!\n",
            encoding="utf-8",
        )
        res = parse_log.parse_log_file(log, tail=0)
        self.assertFalse(res["possible_silent_exit"])


if __name__ == "__main__":
    unittest.main()
