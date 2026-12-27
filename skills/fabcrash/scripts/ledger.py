#!/usr/bin/env python3
"""Append resolved Fabric crash entries to crashes.md while rejecting duplicates.

This is the ONLY fabcrash script permitted to write a file, and it only ever
writes the target crash ledger Markdown file (default: ./crashes.md).
Duplicate detection compares normalized (MC Version, Mod & Version, Root Cause).
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Iterable

HEADER_LINES = [
    "# Crash & Conflict Ledger",
    "",
    "| MC Version | Fabric Loader | Mod & Version | Scope | Root Cause | Fix | Evidence |",
    "| --- | --- | --- | --- | --- | --- | --- |",
]

WS_RE = re.compile(r"\s+")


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
    existing = ""
    if ledger_path.is_file():
        existing = ledger_path.read_text(encoding="utf-8", errors="replace")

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

    ledger_path.parent.mkdir(parents=True, exist_ok=True)
    if not existing.strip():
        with ledger_path.open("w", encoding="utf-8") as fh:
            fh.write("\n".join(HEADER_LINES + [row]) + "\n")
    else:
        prefix = "\n" if not existing.endswith("\n") else ""
        with ledger_path.open("a", encoding="utf-8") as fh:
            fh.write(prefix + row + "\n")
    return True, row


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
    return 0


if __name__ == "__main__":
    sys.exit(main())
