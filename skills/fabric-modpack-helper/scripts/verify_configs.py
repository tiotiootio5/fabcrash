#!/usr/bin/env python3
"""Verify config files for UTF-8 No-BOM, valid JSON, zero trailing blank lines, and multi-line TOML."""

import argparse
import json
import sys
from pathlib import Path

try:
    import tomllib
except ImportError:
    tomllib = None

UTF8_BOM = b"\xef\xbb\xbf"
SKIP_DIRS = {".git", "__pycache__", "node_modules"}
TEXT_EXTENSIONS = {
    ".json",
    ".json5",
    ".toml",
    ".properties",
    ".txt",
    ".cfg",
    ".conf",
    ".yaml",
    ".yml",
    ".md",
}


def iter_files(paths: list[Path]) -> list[Path]:
    result: list[Path] = []
    for path in paths:
        if path.is_file():
            result.append(path)
        elif path.is_dir():
            for child in sorted(path.rglob("*")):
                if any(part in SKIP_DIRS for part in child.parts):
                    continue
                if child.is_file() and child.suffix.lower() in TEXT_EXTENSIONS:
                    result.append(child)
    return result


def has_trailing_blank_line(raw: bytes) -> bool:
    if not raw:
        return False
    if raw.endswith((b"\n\n", b"\r\n\r\n", b"\n\r\n", b"\r\n\n")):
        return True
    lines = raw.splitlines()
    if lines and lines[-1].strip() == b"":
        return True
    return False


def check_file(path: Path) -> list[str]:
    errors: list[str] = []
    raw = path.read_bytes()

    if raw.startswith(UTF8_BOM):
        errors.append("has UTF-8 BOM")
        raw_no_bom = raw[len(UTF8_BOM):]
    else:
        raw_no_bom = raw

    try:
        text = raw_no_bom.decode("utf-8")
    except UnicodeDecodeError as exc:
        errors.append(f"invalid UTF-8 ({exc})")
        return errors

    if has_trailing_blank_line(raw_no_bom):
        errors.append("trailing blank line at EOF")

    suffix = path.suffix.lower()
    if suffix == ".json":
        try:
            json.loads(text)
        except json.JSONDecodeError as exc:
            errors.append(f"invalid JSON (line {exc.lineno}, col {exc.colno}: {exc.msg})")
    elif suffix == ".toml":
        non_empty_lines = [ln for ln in text.splitlines() if ln.strip()]
        if len(non_empty_lines) == 1:
            line = non_empty_lines[0]
            if line.count("=") > 1 or ("[" in line and "=" in line):
                errors.append("TOML appears minified onto a single line (must remain multi-line)")
        if tomllib is not None:
            try:
                tomllib.loads(text)
            except tomllib.TOMLDecodeError as exc:
                errors.append(f"invalid TOML ({exc})")

    return errors


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Verify config files for UTF-8 No-BOM, valid JSON, zero trailing blank lines, and multi-line TOML."
    )
    parser.add_argument("paths", nargs="+", type=Path, help="Files or directories to verify")
    args = parser.parse_args()

    missing = [p for p in args.paths if not p.exists()]
    if missing:
        for p in missing:
            print(f"ERROR: path not found: {p}", file=sys.stderr)
        return 1

    files = iter_files(args.paths)
    failed = 0
    for file_path in files:
        errs = check_file(file_path)
        if errs:
            failed += 1
            print(f"[FAIL] {file_path}: {'; '.join(errs)}")

    print(f"Checked {len(files)} file(s), {failed} failed.")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
