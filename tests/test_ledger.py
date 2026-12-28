"""Unit & end-to-end tests for skills/fabcrash/scripts/ledger.py."""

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

import ledger  # noqa: E402
import parse_log  # noqa: E402


class TestLedger(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="test_ledger_"))

    def tearDown(self) -> None:
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_sodium_crash_parse_and_dedup_save_twice(self) -> None:
        log = self.tmp / "crash-sodium.txt"
        log.write_text(
            "---- Minecraft Crash Report ----\n"
            "[12:00:01] [main/ERROR]: Noise warning 1\n"
            "[12:00:02] [main/ERROR]: Noise warning 2\n"
            "org.spongepowered.asm.mixin.throwables.MixinApplyError: "
            "Apply [sodium.mixins.json:features.render.world.WorldRendererMixin] failed\n"
            "Caused by: java.lang.NoSuchMethodError: net.minecraft.class_761.method_22710\n",
            encoding="utf-8",
        )

        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = parse_log.main([str(log), "--json"])
        self.assertEqual(rc, 0)
        parsed = json.loads(buf.getvalue())
        self.assertIn("MIXIN_FAILURE", parsed["category_counts"])
        evidence_line = next(
            item["line"] for item in parsed["selected"] if "MixinApplyError" in item["text"]
        )

        crashes_md = self.tmp / "crashes.md"
        args = [
            str(crashes_md),
            "--mc-version", "1.21.1",
            "--loader", "0.16.10",
            "--mod", "sodium 0.6.0-beta.1",
            "--scope", "Universal",
            "--root-cause", "MixinApplyError on WorldRendererMixin (NoSuchMethodError)",
            "--fix", "Downgrade sodium to 0.5.11 or match MC version",
            "--evidence", f"crash-sodium.txt:L{evidence_line}",
            "--json",
        ]

        out1 = io.StringIO()
        with redirect_stdout(out1):
            self.assertEqual(ledger.main(args), 0)
        self.assertTrue(json.loads(out1.getvalue())["added"])

        # Save a second time with different spacing/casing -> must be rejected as duplicate.
        args_dup = list(args)
        args_dup[args_dup.index("sodium 0.6.0-beta.1")] = "  Sodium   0.6.0-beta.1 "
        args_dup[args_dup.index("--root-cause") + 1] = "mixinapplyerror on worldrenderermixin (nosuchmethoderror)"

        out2 = io.StringIO()
        with redirect_stdout(out2):
            self.assertEqual(ledger.main(args_dup), 0)
        self.assertFalse(json.loads(out2.getvalue())["added"])

        data_rows = [
            ln for ln in crashes_md.read_text(encoding="utf-8").splitlines()
            if ln.startswith("|") and "MC Version" not in ln and not ln.startswith("| ---")
        ]
        self.assertEqual(len(data_rows), 1, data_rows)

    def test_non_ascii_entry_safe(self) -> None:
        crashes_md = self.tmp / "crashes.md"
        added, row = ledger.add_entry(
            crashes_md,
            mc_version="1.21.1",
            loader="0.16.10",
            mod="mod-ü 1.0.0",
            scope="Hardware",
            root_cause="Driver error — Vulkan Ω",
            fix="Update GPU driver → latest stable",
            evidence="hs_err_pid1.log:L12",
        )
        self.assertTrue(added)
        self.assertIn("Vulkan Ω", row)

    def test_append_does_not_rewrite_existing_file(self) -> None:
        from unittest import mock

        crashes_md = self.tmp / "crashes.md"
        initial = (
            "# My Custom Header\n\n"
            "Keep this note intact.\n\n"
            "| MC Version | Fabric Loader | Mod & Version | Scope | Root Cause | Fix | Evidence |\n"
            "| --- | --- | --- | --- | --- | --- | --- |\n"
            "| 1.20.1 | 0.15.11 | mod-a 1.0 | Universal | Old bug | Updated | old.log:L1 |\n"
        )
        crashes_md.write_text(initial, encoding="utf-8")

        with mock.patch.object(Path, "write_text", side_effect=AssertionError("must append, not rewrite")):
            added, _ = ledger.add_entry(
                crashes_md,
                mc_version="1.21.1",
                loader="0.16.10",
                mod="mod-b 2.0",
                scope="Universal",
                root_cause="New bug",
                fix="Pinned version",
                evidence="latest.log:L42",
            )
        self.assertTrue(added)
        final_text = crashes_md.read_text(encoding="utf-8")
        self.assertTrue(final_text.startswith(initial))
        self.assertIn("| 1.21.1 | 0.16.10 | mod-b 2.0 |", final_text)

    def test_concurrent_threads_keep_one_duplicate_free_entry(self) -> None:
        import threading

        crashes_md = self.tmp / "crashes.md"
        results: list[tuple[bool, str]] = []
        barrier = threading.Barrier(8)

        def add() -> None:
            barrier.wait()
            results.append(
                ledger.add_entry(
                    crashes_md,
                    mc_version="1.21.1",
                    loader="0.16.10",
                    mod="sodium 0.6.0",
                    scope="Universal",
                    root_cause="Same root cause",
                    fix="Update sodium",
                    evidence="latest.log:L42",
                )
            )

        threads = [threading.Thread(target=add) for _ in range(8)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()

        self.assertEqual(sum(added for added, _ in results), 1)
        data_rows = [
            line for line in crashes_md.read_text(encoding="utf-8").splitlines()
            if line.startswith("|") and "MC Version" not in line
            and not line.startswith("| ---")
        ]
        self.assertEqual(len(data_rows), 1)

    def test_refuses_symbolic_link_target(self) -> None:
        target = self.tmp / "real-crashes.md"
        target.write_text("# real ledger\n", encoding="utf-8")
        link = self.tmp / "crashes.md"
        try:
            link.symlink_to(target)
        except (NotImplementedError, OSError):
            self.skipTest("symbolic links unavailable")

        added, detail = ledger.add_entry(
            link,
            mc_version="1.21.1",
            loader="0.16.10",
            mod="mod-b 2.0",
            scope="Universal",
            root_cause="New bug",
            fix="Pinned version",
            evidence="latest.log:L42",
        )
        self.assertFalse(added)
        self.assertIn("symbolic link", detail)
        self.assertEqual(target.read_text(encoding="utf-8"), "# real ledger\n")

    def test_working_ledger_uses_separate_header_and_dedups(self) -> None:
        working_md = self.tmp / "working.md"
        added1, _ = ledger.add_entry(
            working_md,
            mc_version="1.21.1",
            loader="0.16.10",
            mod="sodium 0.6.1",
            scope="Universal",
            root_cause="OK / No crash",
            fix="Keep version (verified working)",
            evidence="latest.log:normal exit",
        )
        added2, reason = ledger.add_entry(
            working_md,
            mc_version="1.21.1",
            loader="0.16.10",
            mod="sodium 0.6.1",
            scope="Universal",
            root_cause="OK / No crash",
            fix="Keep version (verified working)",
            evidence="latest.log:normal exit",
        )
        self.assertTrue(added1)
        self.assertFalse(added2)
        self.assertIn("duplicate", reason)
        content = working_md.read_text(encoding="utf-8")
        self.assertIn("# Working & Compatible Mods Ledger", content)
        self.assertIn("| Status | Note | Evidence |", content)


if __name__ == "__main__":
    unittest.main()
