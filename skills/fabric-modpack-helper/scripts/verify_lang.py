#!/usr/bin/env python3
"""Compare Minecraft lang JSON files against en_us.json and report missing or extra keys."""

import argparse
import json
import sys
from pathlib import Path


def load_lang_dict(path: Path) -> dict[str, object]:
    data = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(data, dict):
        raise ValueError("top-level JSON value must be an object")
    return data


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Compare locale lang JSON files against en_us.json for key parity."
    )
    parser.add_argument("lang_dir", type=Path, help="Directory containing en_us.json and locale *.json files")
    parser.add_argument(
        "--base",
        type=str,
        default="en_us.json",
        help="Base locale filename inside lang_dir (default: en_us.json)",
    )
    args = parser.parse_args()

    if not args.lang_dir.is_dir():
        print(f"ERROR: lang directory not found: {args.lang_dir}", file=sys.stderr)
        return 1

    base_path = args.lang_dir / args.base
    if not base_path.is_file():
        print(f"ERROR: base lang file not found: {base_path}", file=sys.stderr)
        return 1

    try:
        base_keys = set(load_lang_dict(base_path).keys())
    except (UnicodeDecodeError, json.JSONDecodeError, ValueError) as exc:
        print(f"ERROR: failed to parse {base_path}: {exc}", file=sys.stderr)
        return 1

    locale_files = sorted(p for p in args.lang_dir.glob("*.json") if p.name != base_path.name)
    issues = 0

    for locale_path in locale_files:
        try:
            locale_keys = set(load_lang_dict(locale_path).keys())
        except (UnicodeDecodeError, json.JSONDecodeError, ValueError) as exc:
            issues += 1
            print(f"[ERROR] {locale_path.name}: {exc}")
            continue

        missing = sorted(base_keys - locale_keys)
        extra = sorted(locale_keys - base_keys)
        if missing or extra:
            issues += 1
            parts: list[str] = []
            if missing:
                parts.append(f"missing ({len(missing)}): {', '.join(missing)}")
            if extra:
                parts.append(f"extra ({len(extra)}): {', '.join(extra)}")
            print(f"[DIFF] {locale_path.name}: {'; '.join(parts)}")

    print(
        f"Checked {len(locale_files)} locale file(s) against {base_path.name} "
        f"({len(base_keys)} keys), {issues} file(s) with issues."
    )
    return 1 if issues else 0


if __name__ == "__main__":
    sys.exit(main())
