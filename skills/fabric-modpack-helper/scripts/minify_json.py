#!/usr/bin/env python3
"""Minify .json files to single-line UTF-8 No-BOM with zero trailing newline."""

import argparse
import json
import sys
from pathlib import Path

SKIP_DIRS = {".git", "__pycache__", "node_modules"}


def collect_json_files(paths: list[Path]) -> list[Path]:
    files: list[Path] = []
    for path in paths:
        if path.is_file():
            if path.suffix.lower() == ".json":
                files.append(path)
            else:
                print(f"[SKIP] {path}: not a .json file", file=sys.stderr)
        elif path.is_dir():
            for child in sorted(path.rglob("*.json")):
                if any(part in SKIP_DIRS for part in child.parts):
                    continue
                if child.is_file():
                    files.append(child)
    return files


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Minify .json files to single-line UTF-8 No-BOM with zero trailing newline."
    )
    parser.add_argument("paths", nargs="+", type=Path, help="JSON files or directories to minify")
    parser.add_argument(
        "--check",
        action="store_true",
        help="Check whether files are already minified without modifying them",
    )
    args = parser.parse_args()

    missing = [p for p in args.paths if not p.exists()]
    if missing:
        for p in missing:
            print(f"ERROR: path not found: {p}", file=sys.stderr)
        return 1

    files = collect_json_files(args.paths)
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

        minified = json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        if raw != minified:
            changed += 1
            if args.check:
                print(f"[NEEDS MINIFY] {file_path}")
            else:
                file_path.write_bytes(minified)
                print(f"[MINIFIED] {file_path}")

    if args.check:
        print(f"Checked {len(files)} JSON file(s), {changed} need minifying, {errors} error(s).")
        return 1 if (changed or errors) else 0

    print(f"Processed {len(files)} JSON file(s), {changed} updated, {errors} error(s).")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
