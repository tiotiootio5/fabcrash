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

    def test_warn_error_loading_class_not_api_mismatch(self) -> None:
        log = self.tmp / "latest.log"
        log.write_text(
            "[12:00:01] [main/WARN]: Error loading class: com/example/optional/CompatTarget "
            "(java.lang.ClassNotFoundException: com.example.optional.CompatTarget)\n"
            "[12:00:02] [main/INFO]: Stopping!\n",
            encoding="utf-8",
        )
        res = parse_log.parse_log_file(log)
        self.assertNotIn("API_MISMATCH", res["category_counts"])

    def test_oshi_incompatible_class_change_error_is_non_fatal(self) -> None:
        log = self.tmp / "latest.log"
        log.write_text(
            "[12:00:01] [Render thread/WARN]: Failed retrieving info for group processor\n"
            "java.lang.IncompatibleClassChangeError: Found interface oshi.hardware.CentralProcessor, but class was expected\n"
            "    at oshi.hardware.platform.linux.LinuxCentralProcessor.queryProcessorId(LinuxCentralProcessor.java:100)\n"
            "[12:00:05] [Render thread/INFO]: Stopping!\n",
            encoding="utf-8",
        )
        res = parse_log.parse_log_file(log)
        self.assertNotIn("API_MISMATCH", res["category_counts"])
        self.assertIn("NON_FATAL", res["category_counts"])
        self.assertTrue(any(tag == "NON_FATAL" for _, tag, _ in res["selected"]))

    def test_stopping_without_crash_assessed_as_normal_exit(self) -> None:
        log = self.tmp / "latest.log"
        log.write_text(
            "[12:00:01] [Render thread/ERROR]: Minor texture pack error\n"
            "[12:00:02] [Render thread/WARN]: Failed retrieving info for group processor\n"
            "java.lang.IncompatibleClassChangeError: oshi mismatch\n"
            "[12:00:05] [Render thread/INFO]: Stopping!\n",
            encoding="utf-8",
        )
        res = parse_log.parse_log_file(log)
        self.assertFalse(res["possible_silent_exit"])
        self.assertTrue(res["normal_shutdown"])
        assessment = parse_log.build_assessment(res)
        self.assertTrue(
            any("exited normally" in s.lower() or "ditutup normal" in s.lower() for s in assessment["confirmed"]),
            assessment,
        )
        self.assertTrue(
            any("non-fatal" in s.lower() for s in assessment["contributing"]),
            assessment,
        )
        self.assertFalse(
            any("ERROR/FATAL/exception lines present" in s for s in assessment["confirmed"]),
            assessment,
        )

    def test_chain_only_collects_stack_trace_not_warn(self) -> None:
        log = self.tmp / "latest.log"
        log.write_text(
            "Caused by: java.lang.NoSuchMethodError: net.minecraft.class_123.method_456\n"
            "    at com.example.ModA.init(ModA.java:10)\n"
            "[12:00:02] [main/WARN]: Unrelated warning after stack trace\n"
            "    at com.example.ModB.after(ModB.java:20)\n",
            encoding="utf-8",
        )
        res = parse_log.parse_log_file(log, context_lines=0)
        chain_lines = [line for _, tag, line in res["selected"] if tag == "CHAIN"]
        self.assertEqual(chain_lines, ["    at com.example.ModA.init(ModA.java:10)"])

    def test_incompatible_mods_keeps_requires_and_install_with_long_trace(self) -> None:
        import io
        import json
        from contextlib import redirect_stdout

        lines = [
            "[12:00:00] [main/INFO]: Loading Minecraft 1.21.1 with Fabric Loader 0.16.10",
            "[12:00:01] [main/ERROR]: Incompatible mods found!",
            "net.fabricmc.loader.impl.FormattedException: Some of your mods are incompatible with the game or each other!",
            "A potential solution has been determined, this may resolve your problem:",
            "\t - Install fabric-api, version 0.100.0 or later.",
            "More details:",
            "\t - Mod 'Example Mod' (examplemod) 1.0.0 requires any version of fabric-api, which is missing!",
        ]
        for i in range(65):
            lines.append(f"\tat net.fabricmc.loader.impl.FabricLoaderImpl.step{i}(FabricLoaderImpl.java:{100 + i})")
        log = self.tmp / "latest.log"
        log.write_text("\n".join(lines) + "\n", encoding="utf-8")

        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = parse_log.main([str(log), "--max-hits", "12", "--max-chars", "1200", "--json"])
        self.assertEqual(rc, 0)
        raw = buf.getvalue().strip()
        self.assertLessEqual(len(raw), 1200, raw)
        data = json.loads(raw)
        texts = "\n".join(item["text"] for item in data["selected"])
        self.assertIn("Incompatible mods found!", texts)
        self.assertIn("requires any version of fabric-api, which is missing!", texts)
        self.assertIn("Install fabric-api", texts)

    def test_warnings_were_found_kept_even_on_normal_exit(self) -> None:
        log = self.tmp / "latest.log"
        log.write_text(
            "[12:00:00] [main/INFO]: Loading Minecraft 1.21.1 with Fabric Loader 0.16.10\n"
            "[12:00:01] [main/WARN]: Warnings were found!\n"
            " - Mod 'Debugify' (debugify) 1.21.1+1.0 conflicts with any version of 'ToolTip Fix' (tooltipfix)!\n"
            " - While this won't prevent you from starting the game, issues may occur.\n"
            "[12:00:02] [main/INFO]: Loading 100 mods:\n"
            "[12:05:00] [Render thread/INFO]: Stopping!\n",
            encoding="utf-8",
        )
        res = parse_log.parse_log_file(log)
        self.assertTrue(res["normal_shutdown"])
        self.assertIn("WARNING", res["category_counts"])
        warning_lines = [line for _, tag, line in res["selected"] if tag == "WARNING"]
        joined = "\n".join(warning_lines)
        self.assertIn("Warnings were found!", joined)
        self.assertIn("Debugify", joined)
        self.assertIn("ToolTip Fix", joined)

    def test_uncaught_exception_includes_exception_and_first_mod_frame(self) -> None:
        log = self.tmp / "latest.log"
        log.write_text(
            "[12:00:10] [Render thread/ERROR]: Uncaught exception in thread \"Render thread\"\n"
            "java.util.ConcurrentModificationException: null\n"
            "\tat java.base/java.util.HashMap$HashIterator.nextNode(HashMap.java:1605)\n"
            "\tat java.base/java.util.HashMap$KeyIterator.next(HashMap.java:1628)\n"
            "\tat dev.lambdaurora.lambdynlights.LambDynLights.tick(LambDynLights.java:142)\n"
            "\tat net.minecraft.class_310.method_1574(class_310.java:1900)\n",
            encoding="utf-8",
        )
        res = parse_log.parse_log_file(log, context_lines=0)
        texts = "\n".join(line for _, _, line in res["selected"])
        self.assertIn("Uncaught exception in thread", texts)
        self.assertIn("ConcurrentModificationException", texts)
        self.assertIn("lambdynlights", texts)

    def test_stderr_repeated_exception_deduped_and_non_fatal(self) -> None:
        import io
        import json
        from contextlib import redirect_stdout

        log = self.tmp / "latest.log"
        log.write_text(
            "[12:00:05] [Render thread/INFO]: [STDERR]: com.google.gson.JsonSyntaxException: bad json from debugify\n"
            "[12:00:06] [Render thread/INFO]: [STDERR]: com.google.gson.JsonSyntaxException: bad json from debugify\n"
            "[12:00:07] [Render thread/INFO]: [STDERR]: com.google.gson.JsonSyntaxException: bad json from debugify\n"
            "[12:05:00] [Render thread/INFO]: Stopping!\n",
            encoding="utf-8",
        )
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = parse_log.main([str(log), "--json"])
        self.assertEqual(rc, 0)
        data = json.loads(buf.getvalue())
        self.assertTrue(data["normal_shutdown"])
        stderr_hits = [it for it in data["selected"] if "JsonSyntaxException" in it["text"]]
        self.assertEqual(len(stderr_hits), 1)
        self.assertEqual(stderr_hits[0]["tag"], "NON_FATAL")
        self.assertEqual(stderr_hits[0]["repeats"], 3)

    def test_uncaught_exception_skips_com_mojang_frame(self) -> None:
        log = self.tmp / "latest.log"
        log.write_text(
            "[12:00:10] [Render thread/ERROR]: Uncaught exception in thread \"Render thread\"\n"
            "java.lang.IllegalStateException: boom\n"
            "\tat com.mojang.blaze3d.systems.RenderSystem.assertOnRenderThread(RenderSystem.java:100)\n"
            "\tat dev.example.mymod.MyModClient.render(MyModClient.java:42)\n",
            encoding="utf-8",
        )
        res = parse_log.parse_log_file(log, context_lines=0)
        chain_lines = [line for _, tag, line in res["selected"] if tag == "CHAIN"]
        joined = "\n".join(chain_lines)
        self.assertNotIn("com.mojang.blaze3d", joined)
        self.assertIn("dev.example.mymod", joined)

    def test_warnings_block_captures_over_20_bullets(self) -> None:
        log = self.tmp / "latest.log"
        bullets = "".join(
            f" - Mod 'WarnMod{i}' (warnmod{i}) 1.0 conflicts with 'OtherMod{i}'!\n"
            for i in range(1, 31)
        )
        log.write_text(
            "[12:00:01] [main/WARN]: Warnings were found!\n"
            + bullets
            + "[12:05:00] [Render thread/INFO]: Stopping!\n",
            encoding="utf-8",
        )
        res = parse_log.parse_log_file(log, max_hits=60)
        warning_lines = [line for _, tag, line in res["selected"] if tag == "WARNING"]
        self.assertTrue(any("WarnMod30" in ln for ln in warning_lines), warning_lines[-5:])


if __name__ == "__main__":
    unittest.main()
