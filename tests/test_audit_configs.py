"""Unit tests for skills/fabcrash/scripts/audit_configs.py."""

from __future__ import annotations

import shutil
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent.parent / "skills" / "fabcrash" / "scripts"
sys.path.insert(0, str(SCRIPTS_DIR))

import audit_configs  # noqa: E402


class TestAuditConfigs(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="test_audit_configs_"))

    def tearDown(self) -> None:
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_valid_json_and_toml(self) -> None:
        j = self.tmp / "valid.json"
        j.write_text('{\n  "enabled": true\n}\n', encoding="utf-8")
        t = self.tmp / "valid.toml"
        t.write_text('[general]\nenabled = true\n', encoding="utf-8")

        for f in (j, t):
            errs, warns, unsup = audit_configs.audit_file(f)
            self.assertEqual(errs, [])
            self.assertEqual(warns, [])
            self.assertEqual(unsup, [])

    def test_invalid_json_and_toml(self) -> None:
        j = self.tmp / "bad.json"
        j.write_text('{"a": }', encoding="utf-8")
        errs, _, _ = audit_configs.audit_file(j)
        self.assertTrue(any("invalid JSON" in e for e in errs))

        t = self.tmp / "bad.toml"
        t.write_text("[general\nkey = 1\n", encoding="utf-8")
        errs, _, unsup = audit_configs.audit_file(t)
        if audit_configs.tomllib is not None:
            self.assertTrue(any("invalid TOML" in e for e in errs))
        else:
            self.assertTrue(any("Python 3.11+" in u for u in unsup))

    def test_bom_empty_whitespace_and_null_bytes(self) -> None:
        bom = self.tmp / "bom.json"
        bom.write_bytes(b'\xef\xbb\xbf{"ok": true}\n')
        errs, warns, _ = audit_configs.audit_file(bom)
        self.assertEqual(errs, [])
        self.assertTrue(any("BOM" in w for w in warns))

        empty = self.tmp / "empty.json"
        empty.write_bytes(b"")
        _, warns, _ = audit_configs.audit_file(empty)
        self.assertTrue(any("empty file" in w for w in warns))

        ws = self.tmp / "ws.toml"
        ws.write_text("   \n\t\n", encoding="utf-8")
        _, warns, _ = audit_configs.audit_file(ws)
        self.assertTrue(any("only whitespace" in w for w in warns))

        nul = self.tmp / "nul.json"
        nul.write_bytes(b'{"a":1}\x00')
        errs, _, _ = audit_configs.audit_file(nul)
        self.assertTrue(any("null byte" in e for e in errs))

    def test_unsupported_formats_not_marked_invalid(self) -> None:
        for name in ("mod.json5", "mod.cfg", "mod.yaml", "options.txt"):
            p = self.tmp / name
            p.write_text("// comment\nfoo: bar\n", encoding="utf-8")
            errs, warns, unsup = audit_configs.audit_file(p)
            self.assertEqual(errs, [])
            self.assertEqual(warns, [])
            self.assertEqual(len(unsup), 1)
            self.assertIn("[UNSUPPORTED]", unsup[0])


if __name__ == "__main__":
    unittest.main()
