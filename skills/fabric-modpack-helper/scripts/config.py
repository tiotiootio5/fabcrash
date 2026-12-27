#!/usr/bin/env python3
"""Validate and format Minecraft Fabric config files (UTF-8 No-BOM, JSON, multi-line TOML)."""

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


def iter_files(paths: list[Path], extensions: set[str] | None = None) -> list[Path]:
    allowed = extensions if extensions is not None else TEXT_EXTENSIONS
    result: list[Path] = []
    for path in paths:
        if path.is_file():
            result.append(path)
        elif path.is_dir():
            for child in sorted(path.rglob("*")):
                if any(part in SKIP_DIRS for part in child.parts):
                    continue
                if child.is_file() and child.suffix.lower() in allowed:
                    result.append(child)
    return result


def has_trailing_blank_line(raw: bytes) -> bool:
    if not raw:
        return False
    if raw.endswith((b"\n\n", b"\r\n\r\n", b"\n\r\n", b"\r\n\n")):
        return True
    lines = raw.splitlines()
    return bool(lines and lines[-1].strip() == b"")


def check_file(path: Path, strict_eof: bool = False) -> list[str]:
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

    if strict_eof and has_trailing_blank_line(raw_no_bom):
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
                errors.append("TOML appears collapsed onto a single line (keep multi-line)")
        if tomllib is not None:
            try:
                tomllib.loads(text)
            except tomllib.TOMLDecodeError as exc:
                errors.append(f"invalid TOML ({exc})")

    return errors


def rewrite_json(paths: list[Path], compact: bool, indent: int, check_only: bool) -> int:
    files = [p for p in iter_files(paths, {".json"}) if p.suffix.lower() == ".json"]
    changed = 0
    errors = 0

    for file_path in files:
        raw = file_path.read_bytes()
        try:
            data = json.loads(raw.decode("utf-8-sig"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            errors += 1
            print(f"[ERROR] {file_path}: {exc}", file=sys.stderr)
            continue

        if compact:
            rendered = json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        else:
            rendered = (json.dumps(data, ensure_ascii=False, indent=indent) + "\n").encode("utf-8")

        if raw != rendered:
            changed += 1
            if check_only:
                print(f"[NEEDS UPDATE] {file_path}")
            else:
                file_path.write_bytes(rendered)
                print(f"[UPDATED] {file_path}")

    mode = "compact" if compact else "format"
    if check_only:
        print(f"Checked {len(files)} JSON file(s) ({mode}), {changed} need update, {errors} error(s).")
        return 1 if (changed or errors) else 0
    print(f"Processed {len(files)} JSON file(s) ({mode}), {changed} updated, {errors} error(s).")
    return 1 if errors else 0


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Validate and format Fabric modpack config files."
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_check = sub.add_parser("check", help="Validate UTF-8 No-BOM, JSON syntax, and multi-line TOML")
    p_check.add_argument("paths", nargs="+", type=Path, help="Files or directories to check")
    p_check.add_argument("--strict-eof", action="store_true", help="Fail on trailing blank lines at EOF")

    p_fmt = sub.add_parser("format", help="Pretty-print .json files (UTF-8 No-BOM)")
    p_fmt.add_argument("paths", nargs="+", type=Path, help="JSON files or directories")
    p_fmt.add_argument("--indent", type=int, default=2, help="Indentation spaces (default: 2)")
    p_fmt.add_argument("--check", action="store_true", help="Report files that would change without modifying")

    p_compact = sub.add_parser("compact", help="Compact .json files onto a single line (use only when requested)")
    p_compact.add_argument("paths", nargs="+", type=Path, help="JSON files or directories")
    p_compact.add_argument("--check", action="store_true", help="Report files that would change without modifying")

    args = parser.parse_args()
    missing = [p for p in args.paths if not p.exists()]
    if missing:
        for p in missing:
            print(f"ERROR: path not found: {p}", file=sys.stderr)
        return 1

    if args.command == "check":
        files = iter_files(args.paths)
        failed = 0
        for file_path in files:
            errs = check_file(file_path, strict_eof=args.strict_eof)
            if errs:
                failed += 1
                print(f"[FAIL] {file_path}: {'; '.join(errs)}")
        print(f"Checked {len(files)} file(s), {failed} failed.")
        return 1 if failed else 0

    if args.command == "format":
        return rewrite_json(args.paths, compact=False, indent=args.indent, check_only=args.check)

    return rewrite_json(args.paths, compact=True, indent=0, check_only=args.check)


if __name__ == "__main__":
    sys.exit(main())
