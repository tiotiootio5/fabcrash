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


if __name__ == "__main__":
    unittest.main()
