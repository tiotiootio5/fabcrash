"""Validation tests for plugin manifests and referenced repository files."""

from __future__ import annotations

import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


class TestManifestsAndDocs(unittest.TestCase):
    def test_json_manifests_valid_and_aligned(self) -> None:
        ag = json.loads((ROOT / "plugin.json").read_text(encoding="utf-8"))
        claude = json.loads((ROOT / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))
        market = json.loads((ROOT / ".claude-plugin" / "marketplace.json").read_text(encoding="utf-8"))
        codex = json.loads((ROOT / ".codex-plugin" / "plugin.json").read_text(encoding="utf-8"))

        self.assertEqual(ag["name"], "fabcrash")
        self.assertEqual(ag["version"], "1.3.3")
        self.assertEqual(claude["name"], "fabcrash")
        self.assertEqual(market["plugins"][0]["name"], "fabcrash")
        self.assertEqual(market["plugins"][0]["source"], "./")
        self.assertEqual(codex["name"], "fabcrash")
        self.assertEqual(codex["skills"], "./skills")
        self.assertNotIn("skills", claude)  # Claude Code rejects non-standard skills path field.

        # Consistent version and description across all platform manifests.
        self.assertEqual(ag["version"], claude["version"])
        self.assertEqual(ag["version"], codex["version"])
        self.assertEqual(ag["description"], claude["description"])
        self.assertEqual(ag["description"], market["plugins"][0]["description"])
        self.assertEqual(ag["description"], codex["description"])

    def test_referenced_files_exist(self) -> None:
        expected = [
            "commands/fabcrash.md",
            "rules/AGENTS.md",
            "skills/fabcrash/SKILL.md",
            "skills/fabcrash/references/crash-ledger-template.md",
            "skills/fabcrash/references/scripts.md",
            "skills/fabcrash/scripts/audit_mods.py",
            "skills/fabcrash/scripts/audit_configs.py",
            "skills/fabcrash/scripts/check_mrpack.py",
            "skills/fabcrash/scripts/ledger.py",
            "skills/fabcrash/scripts/parse_log.py",
            "skills/fabcrash/scripts/reach.py",
            "skills/fabcrash/scripts/triage.py",
            "skills/search-fabcrash/SKILL.md",
            "assets/icon.svg",
            "CHANGELOG.md",
            "README.md",
            "LICENSE",
        ]
        for rel in expected:
            self.assertTrue((ROOT / rel).is_file(), f"Missing expected file: {rel}")

    def test_skill_frontmatter(self) -> None:
        for rel, name in (
            ("skills/fabcrash/SKILL.md", "fabcrash"),
            ("skills/search-fabcrash/SKILL.md", "search-fabcrash"),
        ):
            text = (ROOT / rel).read_text(encoding="utf-8")
            self.assertTrue(text.startswith("---\n"), f"{rel} missing YAML frontmatter start")
            self.assertIn(f"name: {name}\n", text)
            self.assertIn("description:", text)

    def test_fabcrash_command_documents_session_controls_and_status_output(self) -> None:
        command = (ROOT / "commands" / "fabcrash.md").read_text(encoding="utf-8")
        skill = (ROOT / "skills" / "fabcrash" / "SKILL.md").read_text(encoding="utf-8")

        self.assertIn("`off`", command)
        self.assertIn("`status`", command)
        self.assertIn("rest of the session", command)
        self.assertIn("installed plugin version", skill)
        self.assertIn("✔️", skill)
        self.assertIn("⚠️", skill)
        self.assertIn("Do not make background network requests", skill)


if __name__ == "__main__":
    unittest.main()
