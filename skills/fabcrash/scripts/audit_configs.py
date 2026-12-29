#!/usr/bin/env python3
"""Read-only validator for Minecraft Fabric configuration directories and files.

Validates:
- UTF-8 decoding (and warns on UTF-8 BOM)
- Empty, whitespace-only, or binary/null-byte suspicious config files
- JSON syntax (.json)
- TOML syntax (.toml) via Python stdlib tomllib (Python 3.11+)

Unsupported formats (e.g. .json5, .cfg, .conf, .yaml, .properties) are reported
as unsupported, NOT invalid. Never modifies or minifies files.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Iterable

try:
    import tomllib  # Python 3.11+
except ImportError:  # pragma: no cover
    tomllib = None

UTF8_BOM = b"\xef\xbb\xbf"
MAX_CONFIG_FILE_BYTES = 8 * 1024 * 1024
SKIP_DIRS = {".git", "__pycache__", "node_modules"}
SUPPORTED_EXTENSIONS = {".json", ".toml"}
KNOWN_UNSUPPORTED_EXTENSIONS = {
    ".json5",
    ".jsonc",
    ".cfg",
    ".conf",
    ".properties",
    ".yaml",
    ".yml",
    ".ini",
    ".snbt",
    ".txt",
}


def _configure_stdio() -> None:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(errors="replace")
            except (OSError, ValueError):
                pass


def _strip_json_comments(text: str) -> tuple[str, bool]:
    """Strip // and /* */ comments outside JSON string literals.

    Returns (stripped_text, found_comment).
    """
    out: list[str] = []
    i = 0
    n = len(text)
    in_string = False
    escape = False
    found = False

    while i < n:
        ch = text[i]
        if in_string:
            out.append(ch)
            if escape:
                escape = False
            elif ch == "\\":
                escape = True
            elif ch == '"':
                in_string = False
            i += 1
            continue

        if ch == '"':
            in_string = True
            out.append(ch)
            i += 1
        elif ch == "/" and i + 1 < n and text[i + 1] == "/":
            found = True
            i += 2
            while i < n and text[i] not in ("\n", "\r"):
                i += 1
        elif ch == "/" and i + 1 < n and text[i + 1] == "*":
            found = True
            i += 2
            while i + 1 < n and not (text[i] == "*" and text[i + 1] == "/"):
                if text[i] == "\n":
                    out.append("\n")
                i += 1
            i = min(i + 2, n)
        else:
            out.append(ch)
            i += 1

    return "".join(out), found


def iter_config_files(paths: list[Path]) -> list[Path]:
    result: list[Path] = []
    for path in paths:
        if path.is_symlink():
            continue
        if path.is_file():
            result.append(path)
        elif path.is_dir():
            for child in sorted(path.rglob("*")):
                if any(part in SKIP_DIRS for part in child.parts):
                    continue
                if child.is_symlink():
                    continue
                if child.is_file():
                    result.append(child)
    return result


def audit_file(path: Path) -> tuple[list[str], list[str], list[str]]:
    """Inspect a single config file.

    Returns (errors, warnings, unsupported_notes).
    """
    errors: list[str] = []
    warnings: list[str] = []
    unsupported: list[str] = []

    if path.is_symlink():
        warnings.append(f"[WARNING] {path}: symlink skipped for safety")
        return errors, warnings, unsupported

    suffix = path.suffix.lower()
    is_options_txt = path.name.lower() == "options.txt"
    if suffix not in SUPPORTED_EXTENSIONS and not is_options_txt:
        if suffix in KNOWN_UNSUPPORTED_EXTENSIONS or suffix:
            unsupported.append(
                f"[UNSUPPORTED] {path}: format '{suffix}' is not parsed by stdlib validator (not marked invalid)"
            )
        else:
            unsupported.append(
                f"[UNSUPPORTED] {path}: file has no extension (skipped, not marked invalid)"
            )
        return errors, warnings, unsupported

    try:
        if path.stat().st_size > MAX_CONFIG_FILE_BYTES:
            warnings.append(
                f"[WARNING] {path}: file exceeds size limit "
                f"(> {MAX_CONFIG_FILE_BYTES} bytes, skipped)"
            )
            return errors, warnings, unsupported
        raw = path.read_bytes()
    except OSError as exc:
        errors.append(f"[ERROR] {path}: failed to read file ({exc})")
        return errors, warnings, unsupported

    if b"\x00" in raw:
        errors.append(f"[ERROR] {path}: contains null byte(s) (possibly corrupted or binary file)")
        return errors, warnings, unsupported

    if not raw:
        warnings.append(f"[WARNING] {path}: empty file (0 bytes)")
        return errors, warnings, unsupported

    if raw.startswith(UTF8_BOM):
        warnings.append(f"[WARNING] {path}: starts with UTF-8 BOM (some parsers reject BOM)")
        raw_text_bytes = raw[len(UTF8_BOM):]
    else:
        raw_text_bytes = raw

    try:
        text = raw_text_bytes.decode("utf-8")
    except UnicodeDecodeError as exc:
        errors.append(f"[ERROR] {path}: invalid UTF-8 encoding ({exc})")
        return errors, warnings, unsupported

    if not text.strip():
        warnings.append(f"[WARNING] {path}: file contains only whitespace")
        return errors, warnings, unsupported

    if suffix == ".json":
        try:
            json.loads(text)
        except json.JSONDecodeError as exc:
            stripped, had_comments = _strip_json_comments(text)
            if had_comments:
                try:
                    json.loads(stripped)
                except json.JSONDecodeError as exc2:
                    errors.append(
                        f"[ERROR] {path}: invalid JSON even after stripping comments "
                        f"(line {exc2.lineno}, col {exc2.colno}: {exc2.msg})"
                    )
                else:
                    warnings.append(
                        f"[WARNING] {path}: JSON contains comments (valid after stripping comments; strict JSON parsers may reject it)"
                    )
            else:
                errors.append(
                    f"[ERROR] {path}: invalid JSON (line {exc.lineno}, col {exc.colno}: {exc.msg})"
                )
    elif is_options_txt:
        seen_keys: dict[str, int] = {}
        for lineno, line in enumerate(text.splitlines(), start=1):
            stripped = line.strip()
            if not stripped:
                continue
            if ":" not in line:
                errors.append(f"[ERROR] {path}: malformed options.txt line {lineno} (missing ':')")
                continue
            key = line.split(":", 1)[0]
            if key in seen_keys:
                warnings.append(
                    f"[WARNING] {path}: duplicate key '{key}' (line {lineno}, first at line {seen_keys[key]})"
                )
            else:
                seen_keys[key] = lineno
    elif suffix == ".toml":
        if tomllib is None:
            unsupported.append(
                f"[UNSUPPORTED] {path}: TOML validation requires Python 3.11+ tomllib (not marked invalid)"
            )
        else:
            try:
                tomllib.loads(text)
            except tomllib.TOMLDecodeError as exc:
                errors.append(f"[ERROR] {path}: invalid TOML ({exc})")

    return errors, warnings, unsupported


def main(argv: Iterable[str] | None = None) -> int:
    _configure_stdio()
    parser = argparse.ArgumentParser(
        description=(
            "Read-only validator for Fabric config files (.json and .toml). "
            "Unsupported formats are reported as unsupported, not invalid."
        )
    )
    parser.add_argument("paths", nargs="+", type=Path, help="Config files or directories to audit")
    parser.add_argument(
        "--strict",
        action="store_true",
        help="Return non-zero exit code on warnings as well as errors",
    )
    parser.add_argument(
        "--quiet-unsupported",
        action="store_true",
        help="(Default behavior; kept for compatibility) Suppress per-file [UNSUPPORTED] lines",
    )
    parser.add_argument(
        "--show-unsupported",
        action="store_true",
        help="Include per-file [UNSUPPORTED] lines (hidden by default to save tokens)",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Emit compact machine-readable JSON output",
    )
    args = parser.parse_args(list(argv) if argv is not None else None)

    missing = [p for p in args.paths if not p.exists()]
    if missing:
        for p in missing:
            print(f"ERROR: path not found: {p}", file=sys.stderr)
        return 1

    files = iter_config_files(args.paths)
    all_errors: list[str] = []
    all_warnings: list[str] = []
    all_unsupported: list[str] = []

    for f in files:
        errs, warns, unsup = audit_file(f)
        all_errors.extend(errs)
        all_warnings.extend(warns)
        all_unsupported.extend(unsup)

    if args.json:
        payload: dict[str, object] = {
            "audited": len(files),
            "errors": all_errors,
            "warnings": all_warnings,
            "unsupported_count": len(all_unsupported),
        }
        if args.show_unsupported and not args.quiet_unsupported:
            payload["unsupported"] = all_unsupported
        print(json.dumps(payload, separators=(",", ":")))
    else:
        for line in all_errors:
            print(line)
        for line in all_warnings:
            print(line)
        if args.show_unsupported and not args.quiet_unsupported:
            for line in all_unsupported:
                print(line)

        print(
            f"Audited {len(files)} file(s): "
            f"{len(all_errors)} error(s), {len(all_warnings)} warning(s), "
            f"{len(all_unsupported)} unsupported."
        )
    if all_errors or (args.strict and all_warnings):
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
