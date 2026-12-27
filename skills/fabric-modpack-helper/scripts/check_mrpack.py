#!/usr/bin/env python3
"""Validate a .mrpack archive's modrinth.index.json fileSize, sha1, and sha512 fields."""

import argparse
import json
import re
import sys
import zipfile
from pathlib import Path

SHA1_RE = re.compile(r"^[0-9a-fA-F]{40}$")
SHA512_RE = re.compile(r"^[0-9a-fA-F]{128}$")


def load_index(target: Path) -> dict:
    if target.suffix.lower() == ".json":
        return json.loads(target.read_text(encoding="utf-8-sig"))
    with zipfile.ZipFile(target, "r") as zf:
        if "modrinth.index.json" not in zf.namelist():
            raise ValueError("modrinth.index.json not found in archive")
        return json.loads(zf.read("modrinth.index.json").decode("utf-8-sig"))


def validate_index(index: dict) -> list[str]:
    errors: list[str] = []
    for key in ("formatVersion", "game", "versionId", "name", "dependencies", "files"):
        if key not in index:
            errors.append(f"missing top-level key '{key}'")

    files = index.get("files")
    if not isinstance(files, list):
        errors.append("'files' must be a JSON array")
        return errors

    for i, entry in enumerate(files):
        label = f"files[{i}]"
        if not isinstance(entry, dict):
            errors.append(f"{label}: entry must be an object")
            continue

        path = entry.get("path")
        if not isinstance(path, str) or not path.strip():
            errors.append(f"{label}: missing or invalid 'path'")
        else:
            label = f"files[{i}] ({path})"

        file_size = entry.get("fileSize")
        if isinstance(file_size, bool) or not isinstance(file_size, int) or file_size <= 0:
            errors.append(f"{label}: 'fileSize' must be a positive integer")

        hashes = entry.get("hashes")
        if not isinstance(hashes, dict):
            errors.append(f"{label}: missing or invalid 'hashes' object")
        else:
            sha1 = hashes.get("sha1")
            if not isinstance(sha1, str) or not SHA1_RE.match(sha1):
                errors.append(f"{label}: missing or invalid 'hashes.sha1' (expected 40 hex chars)")
            sha512 = hashes.get("sha512")
            if not isinstance(sha512, str) or not SHA512_RE.match(sha512):
                errors.append(f"{label}: missing or invalid 'hashes.sha512' (expected 128 hex chars)")

        downloads = entry.get("downloads")
        if not isinstance(downloads, list) or not downloads:
            errors.append(f"{label}: 'downloads' must be a non-empty list")

    return errors


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Validate a .mrpack archive or modrinth.index.json file."
    )
    parser.add_argument("target", type=Path, help="Path to .mrpack archive or modrinth.index.json")
    args = parser.parse_args()

    if not args.target.is_file():
        print(f"ERROR: file not found: {args.target}", file=sys.stderr)
        return 1

    try:
        index = load_index(args.target)
    except (zipfile.BadZipFile, json.JSONDecodeError, ValueError, UnicodeDecodeError) as exc:
        print(f"ERROR: failed to read {args.target}: {exc}", file=sys.stderr)
        return 1

    errors = validate_index(index)
    for err in errors:
        print(f"[FAIL] {err}")

    file_count = len(index.get("files", [])) if isinstance(index.get("files"), list) else 0
    print(f"Validated {args.target.name}: {file_count} files[] entry/entries, {len(errors)} error(s).")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
