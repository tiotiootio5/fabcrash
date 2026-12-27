#!/usr/bin/env python3
"""Append resolved Fabric crash entries to crashes.md while rejecting duplicates.

This is the ONLY fabcrash script permitted to write a file, and it only ever
writes the target crash ledger Markdown file (default: ./crashes.md).
Duplicate detection compares normalized (MC Version, Mod & Version, Root Cause).
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import threading
from pathlib import Path
from typing import Iterable
from contextlib import contextmanager

HEADER_LINES = [
    "# Crash & Conflict Ledger",
    "",
    "| MC Version | Fabric Loader | Mod & Version | Scope | Root Cause | Fix | Evidence |",
    "| --- | --- | --- | --- | --- | --- | --- |",
]

WORKING_HEADER_LINES = [
    "# Working & Compatible Mods Ledger",
    "",
    "| MC Version | Fabric Loader | Mod & Version | Scope | Status | Note | Evidence |",
    "| --- | --- | --- | --- | --- | --- | --- |",
]

WS_RE = re.compile(r"\s+")
_PROCESS_LOCK = threading.Lock()


@contextmanager
def _locked_ledger(ledger_path: Path):
    """Serialize ledger reads and appends within and across processes."""
    with _PROCESS_LOCK:
        with ledger_path.open("a+b") as fh:
            try:
                if os.name == "nt":
                    import msvcrt
                    fh.seek(0)
                    msvcrt.locking(fh.fileno(), msvcrt.LK_LOCK, 1)
                else:
                    import fcntl
                    fcntl.flock(fh.fileno(), fcntl.LOCK_EX)
            except (OSError, ImportError) as exc:
                yield fh, f"cannot lock ledger: {exc}"
                return
            try:
                yield fh, None
            finally:
                try:
                    if os.name == "nt":
                        import msvcrt
                        fh.seek(0)
                        msvcrt.locking(fh.fileno(), msvcrt.LK_UNLCK, 1)
                    else:
                        import fcntl
                        fcntl.flock(fh.fileno(), fcntl.LOCK_UN)
                except (OSError, ImportError):
                    pass


def _configure_stdio() -> None:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(errors="replace")
            except (OSError, ValueError):
                pass


def _escape_cell(value: str) -> str:
    return WS_RE.sub(" ", value.strip()).replace("|", "\\|")


def _normalize_key(mc_version: str, mod: str, root_cause: str) -> tuple[str, str, str]:
    def _norm(s: str) -> str:
        return WS_RE.sub(" ", s.strip().strip("`")).lower()

    return (_norm(mc_version), _norm(mod), _norm(root_cause))


def _split_row(line: str) -> list[str]:
    # Split on unescaped '|' characters.
    parts = re.split(r"(?<!\\)\|", line.strip().strip("|"))
    return [p.strip() for p in parts]


def parse_existing_keys(text: str) -> set[tuple[str, str, str]]:
    keys: set[tuple[str, str, str]] = set()
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped.startswith("|") or not stripped.endswith("|"):
            continue
        cells = _split_row(stripped)
        if len(cells) < 7:
            continue
        # Skip header and separator rows.
        if cells[0].lower() == "mc version" or set(cells[0]) <= {"-", ":", " "}:
            continue
        keys.add(_normalize_key(cells[0], cells[2], cells[4]))
    return keys


def add_entry(
    ledger_path: Path,
    *,
    mc_version: str,
    loader: str,
    mod: str,
    scope: str,
    root_cause: str,
    fix: str,
    evidence: str,
) -> tuple[bool, str]:
    """Add a row to ledger_path if no duplicate (MC Version, Mod & Version, Root Cause) exists.

    Returns (added, row_or_reason).
    """
    if ledger_path.is_symlink():
        return False, f"cannot write ledger: refusing symbolic link target {ledger_path}"

    try:
        ledger_path.parent.mkdir(parents=True, exist_ok=True)
        with _locked_ledger(ledger_path) as (fh, lock_error):
            if lock_error:
                return False, lock_error

            fh.seek(0)
            raw = fh.read()
            try:
                existing = raw.decode("utf-8-sig")
            except UnicodeDecodeError as exc:
                return False, f"cannot read ledger as UTF-8: {exc}"

            key = _normalize_key(mc_version, mod, root_cause)
            if key in parse_existing_keys(existing):
                return False, "duplicate entry (same MC Version, Mod & Version, and Root Cause)"

            row = (
                f"| {_escape_cell(mc_version)} "
                f"| {_escape_cell(loader)} "
                f"| {_escape_cell(mod)} "
                f"| {_escape_cell(scope)} "
                f"| {_escape_cell(root_cause)} "
                f"| {_escape_cell(fix)} "
                f"| {_escape_cell(evidence)} |"
            )

            fh.seek(0, os.SEEK_END)
            if not existing.strip():
                header = WORKING_HEADER_LINES if ledger_path.name.lower() == "working.md" else HEADER_LINES
                payload = "\n".join(header + [row]) + "\n"
            else:
                prefix = "\n" if not existing.endswith("\n") else ""
                payload = prefix + row + "\n"

            fh.write(payload.encode("utf-8"))
            fh.flush()
            os.fsync(fh.fileno())
            return True, row
    except (OSError, ValueError) as exc:
        return False, f"cannot write ledger: {exc}"


def main(argv: Iterable[str] | None = None) -> int:
    _configure_stdio()
    parser = argparse.ArgumentParser(
        description="Append a resolved crash entry to crashes.md while rejecting duplicates."
    )
    parser.add_argument("ledger", nargs="?", type=Path, default=Path("crashes.md"), help="Target ledger file (default: crashes.md)")
    parser.add_argument("--mc-version", required=True, help="Minecraft version (e.g. 1.21.1)")
    parser.add_argument("--loader", required=True, help="Fabric Loader version (e.g. 0.16.10)")
    parser.add_argument("--mod", required=True, help="Mod & version (e.g. sodium 0.6.0)")
    parser.add_argument("--scope", choices=("Universal", "Hardware"), default="Universal", help="Crash scope")
    parser.add_argument("--root-cause", required=True, help="Concise root cause")
    parser.add_argument("--fix", required=True, help="Fix applied")
    parser.add_argument("--evidence", required=True, help="Log filename and line reference")
    parser.add_argument("--json", action="store_true", help="Emit compact machine-readable JSON output")
    args = parser.parse_args(list(argv) if argv is not None else None)

    added, detail = add_entry(
        args.ledger,
        mc_version=args.mc_version,
        loader=args.loader,
        mod=args.mod,
        scope=args.scope,
        root_cause=args.root_cause,
        fix=args.fix,
        evidence=args.evidence,
    )

    if args.json:
        print(json.dumps({"ledger": str(args.ledger), "added": added, "detail": detail}, separators=(",", ":")))
    else:
        status = "ADDED" if added else "SKIPPED"
        print(f"[{status}] {args.ledger}: {detail}")
    if not added and detail.startswith("cannot "):
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
