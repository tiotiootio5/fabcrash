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


if __name__ == "__main__":
    unittest.main()
