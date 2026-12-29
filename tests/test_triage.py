"""Unit tests for skills/fabcrash/scripts/triage.py."""

from __future__ import annotations

import io
import json
import shutil
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent.parent / "skills" / "fabcrash" / "scripts"
sys.path.insert(0, str(SCRIPTS_DIR))

import triage  # noqa: E402


class TestTriage(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="test_triage_"))

    def tearDown(self) -> None:
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_one_shot_triage_compact_json(self) -> None:
        (self.tmp / "latest.log").write_text(
            "[12:00:00] [main/ERROR]: Incompatible mods found!\n",
            encoding="utf-8",
        )
        (self.tmp / "options.txt").write_text("fov:1.0\nbadline\n", encoding="utf-8")
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = triage.main([str(self.tmp), "--max-chars", "4000"])
        self.assertEqual(rc, 0)
        raw = buf.getvalue().strip()
        self.assertNotIn("\n", raw)  # compact single-line JSON
        data = json.loads(raw)
        self.assertTrue(data["found_any"])
        self.assertIn("logs", data)
        self.assertIn("configs", data)
        self.assertEqual(data["configs"]["exit_code"], 1)

    def test_max_chars_trims_messages_and_errors(self) -> None:
        mods_dir = self.tmp / "mods"
        mods_dir.mkdir()
        import zipfile
        for i in range(20):
            with zipfile.ZipFile(mods_dir / f"mod_{i}.jar", "w") as zf:
                zf.writestr(
                    "fabric.mod.json",
                    json.dumps({"schemaVersion": 1, "id": f"mod_{i}", "version": "1.0.0", "depends": {f"missing_dep_{i}": "*"}}),
                )
        cfg_dir = self.tmp / "config"
        cfg_dir.mkdir()
        for i in range(20):
            (cfg_dir / f"cfg_{i}.json").write_text("{bad json " + ("x" * 60), encoding="utf-8")

        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = triage.main([str(self.tmp), "--max-chars", "800"])
        self.assertEqual(rc, 0)
        raw = buf.getvalue().strip()
        self.assertLessEqual(len(raw), 800, f"Exceeded max-chars: {len(raw)} > 800")
        data = json.loads(raw)
        self.assertTrue(data.get("truncated"))

    def test_pojavlauncher_latestlog_and_dot_minecraft(self) -> None:
        mc = self.tmp / ".minecraft"
        mc.mkdir()
        (self.tmp / "latestlog.txt").write_text(
            "org.spongepowered.asm.mixin.throwables.MixinApplyError: pojav test\n",
            encoding="utf-8",
        )
        (mc / "options.txt").write_text("fov:1.0\n", encoding="utf-8")
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = triage.main([str(self.tmp), "--max-chars", "4000"])
        self.assertEqual(rc, 0)
        data = json.loads(buf.getvalue())
        self.assertTrue(data["found_any"])
        self.assertIn("logs", data)
        self.assertTrue(any(item["name"] == "latestlog.txt" for item in data["logs"]))
        self.assertIn("configs", data)

    def test_spaces_and_non_ascii_paths_from_any_cwd(self) -> None:
        import subprocess
        import zipfile

        pack_dir = self.tmp / "My Fabric Pack — 测试"
        (pack_dir / "logs").mkdir(parents=True)
        (pack_dir / "mods").mkdir()
        (pack_dir / "config").mkdir()
        (pack_dir / "logs" / "latest.log").write_text(
            "[12:00:00] [main/INFO]: Loading Minecraft 1.21.1 with Fabric Loader 0.16.10\n"
            "[12:00:01] [main/INFO]: Stopping!\n",
            encoding="utf-8",
        )
        with zipfile.ZipFile(pack_dir / "mods" / "mod — 1.jar", "w") as zf:
            zf.writestr("fabric.mod.json", json.dumps({"schemaVersion": 1, "id": "mod_one", "version": "1.0.0"}))
        (pack_dir / "config" / "cfg — 1.json").write_text('{"ok": true}\n', encoding="utf-8")

        triage_script = Path(__file__).resolve().parent.parent / "skills" / "fabcrash" / "scripts" / "triage.py"
        r = subprocess.run(
            [sys.executable, str(triage_script), str(pack_dir)],
            cwd=str(self.tmp),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        self.assertEqual(r.returncode, 0, r.stderr)
        data = json.loads(r.stdout)
        self.assertTrue(data["found_any"])
        self.assertEqual(data["mods"]["mods"], 1)
        self.assertEqual(data["configs"]["audited"], 1)

    def test_detects_mc_loader_java_from_log(self) -> None:
        import zipfile

        (self.tmp / "logs").mkdir()
        (self.tmp / "mods").mkdir()
        (self.tmp / "logs" / "latest.log").write_text(
            "[12:00:00] [main/INFO]: Loading Minecraft 1.21.1 with Fabric Loader 0.16.10\n"
            "[12:00:00] [main/INFO]: Loading 12 mods:\n"
            "[12:00:00] [main/INFO]: \t- java 21\n"
            "[12:00:01] [main/INFO]: Stopping!\n",
            encoding="utf-8",
        )
        with zipfile.ZipFile(self.tmp / "mods" / "needs_java22.jar", "w") as zf:
            zf.writestr(
                "fabric.mod.json",
                json.dumps({
                    "schemaVersion": 1,
                    "id": "needs_java22",
                    "version": "1.0.0",
                    "depends": {"minecraft": "1.21.1", "fabricloader": ">=0.16.0", "java": ">=22"},
                }),
            )

        report = triage.run_triage(self.tmp)
        self.assertEqual(report.get("detected"), {"mc_version": "1.21.1", "loader_version": "0.16.10", "java_version": "21"})
        self.assertEqual(report["mods"]["errors"], 1)
        self.assertTrue(any("[JAVA_INCOMPATIBLE]" in m for m in report["mods"]["messages"]))

    def test_incompatible_mods_explanation_preserved_in_triage(self) -> None:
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
        (self.tmp / "latest.log").write_text("\n".join(lines) + "\n", encoding="utf-8")

        report = triage.run_triage(self.tmp, max_chars=4000)
        self.assertIn("logs", report)
        texts = "\n".join(item["text"] for item in report["logs"][0]["selected"])
        self.assertIn("Incompatible mods found!", texts)
        self.assertIn("requires any version of fabric-api, which is missing!", texts)
        self.assertIn("Install fabric-api", texts)

    def test_triage_keeps_all_15_missing_deps_and_reports_omitted_note(self) -> None:
        lines = [
            "[12:00:00] [main/INFO]: Loading Minecraft 1.21.1 with Fabric Loader 0.16.10",
            "[12:00:01] [main/ERROR]: Incompatible mods found!",
            "net.fabricmc.loader.impl.FormattedException: Some of your mods are incompatible with the game or each other!",
            "A potential solution has been determined, this may resolve your problem:",
        ]
        for i in range(1, 16):
            lines.append(f"\t - Install dep_{i:02d}, version 1.0.0 or later.")
        lines.append("More details:")
        for i in range(1, 16):
            lines.append(f"\t - Mod 'Mod {i}' (mod_{i}) 1.0.0 requires any version of dep_{i:02d}, which is missing!")
        for i in range(60):
            lines.append(f"\tat net.fabricmc.loader.impl.FabricLoaderImpl.step{i}(FabricLoaderImpl.java:{100 + i})")
        (self.tmp / "latest.log").write_text("\n".join(lines) + "\n", encoding="utf-8")

        report = triage.run_triage(self.tmp, max_chars=4000)
        log_entry = report["logs"][0]
        texts = "\n".join(item["text"] for item in log_entry["selected"])
        for i in range(1, 16):
            self.assertIn(f"dep_{i:02d}", texts, f"Missing dep_{i:02d} in triage output")

        # Tight cap: must report omitted count and parse_log.py hint.
        tight = triage.run_triage(self.tmp, max_chars=1200)
        tight_log = tight["logs"][0]
        self.assertGreater(tight_log.get("omitted_hits", 0), 0)
        note = str(tight_log.get("omitted_note", ""))
        self.assertIn("parse_log.py", note)
        self.assertIn(str(tight_log["omitted_hits"]), note)

    def test_triage_displays_warnings_uncaught_and_stderr_repeats(self) -> None:
        (self.tmp / "latest.log").write_text(
            "[12:00:00] [main/INFO]: Loading Minecraft 1.21.1 with Fabric Loader 0.16.10\n"
            "[12:00:01] [main/WARN]: Warnings were found!\n"
            " - Mod 'Debugify' (debugify) conflicts with any version of 'ToolTip Fix' (tooltipfix)!\n"
            "[12:00:02] [Render thread/INFO]: [STDERR]: com.google.gson.JsonSyntaxException: bad json\n"
            "[12:00:03] [Render thread/INFO]: [STDERR]: com.google.gson.JsonSyntaxException: bad json\n"
            "[12:00:04] [Render thread/INFO]: [STDERR]: com.google.gson.JsonSyntaxException: bad json\n"
            "[12:00:10] [Render thread/ERROR]: Uncaught exception in thread \"Render thread\"\n"
            "java.util.ConcurrentModificationException: null\n"
            "\tat java.base/java.util.HashMap$HashIterator.nextNode(HashMap.java:1605)\n"
            "\tat dev.lambdaurora.lambdynlights.LambDynLights.tick(LambDynLights.java:142)\n"
            "[12:05:00] [Render thread/INFO]: Stopping!\n",
            encoding="utf-8",
        )
        report = triage.run_triage(self.tmp, max_chars=4000)
        selected = report["logs"][0]["selected"]
        texts = "\n".join(it["text"] for it in selected)
        self.assertIn("Warnings were found!", texts)
        self.assertIn("Debugify", texts)
        self.assertIn("ToolTip Fix", texts)
        self.assertIn("ConcurrentModificationException", texts)
        self.assertIn("lambdynlights", texts)
        stderr_hits = [it for it in selected if "JsonSyntaxException" in it["text"]]
        self.assertEqual(len(stderr_hits), 1)
        self.assertEqual(stderr_hits[0]["tag"], "NON_FATAL")
        self.assertEqual(stderr_hits[0]["repeats"], 3)


if __name__ == "__main__":
    unittest.main()
