#!/usr/bin/env python3
"""Validate a Modrinth .mrpack archive or modrinth.index.json against the MRPACK v1 spec.

Read-only: never downloads external URLs and never extracts archive contents to disk.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import zipfile
from pathlib import Path, PurePosixPath
from typing import Iterable
from urllib.parse import urlparse

SHA1_RE = re.compile(r"^[0-9a-fA-F]{40}$")
SHA512_RE = re.compile(r"^[0-9a-fA-F]{128}$")
DRIVE_LETTER_RE = re.compile(r"^[a-zA-Z]:")
VALID_ENV_VALUES = {"required", "optional", "unsupported"}
TRUSTED_DOWNLOAD_HOSTS = {
    "cdn.modrinth.com",
    "github.com",
    "raw.githubusercontent.com",
    "gitlab.com",
}
MAX_ARCHIVE_ENTRIES = 10_000
MAX_ARCHIVE_UNCOMPRESSED_BYTES = 512 * 1024 * 1024
MAX_ARCHIVE_ENTRY_BYTES = 128 * 1024 * 1024
MAX_INDEX_BYTES = 16 * 1024 * 1024


def is_safe_relative_path(raw_path: str) -> str | None:
    """Return an error reason if raw_path is unsafe or non-relative, else None."""
    if not raw_path or not raw_path.strip():
        return "empty path"
    if "\x00" in raw_path:
        return "contains null byte"
    if "\\" in raw_path:
        return "contains backslash (use forward slashes '/' in MRPACK paths)"
    if raw_path.startswith("/") or DRIVE_LETTER_RE.match(raw_path):
        return "must be a relative path (no leading '/' or drive letter)"
    posix = PurePosixPath(raw_path)
    if ".." in posix.parts:
        return "path traversal ('..') is not allowed"
    return None


def validate_index(index: object) -> tuple[list[str], list[str]]:
    """Validate a parsed modrinth.index.json object. Returns (errors, warnings)."""
    errors: list[str] = []
    warnings: list[str] = []

    if not isinstance(index, dict):
        return ["modrinth.index.json top-level value must be a JSON object"], warnings

    required_keys = ("formatVersion", "game", "versionId", "name", "dependencies", "files")
    for key in required_keys:
        if key not in index:
            errors.append(f"missing top-level key '{key}'")

    if "formatVersion" in index:
        fv = index["formatVersion"]
        if isinstance(fv, bool) or fv != 1:
            errors.append(f"'formatVersion' must be integer 1 (got {fv!r})")

    if "game" in index and index["game"] != "minecraft":
        errors.append(f"'game' must be 'minecraft' (got {index['game']!r})")

    for str_key in ("versionId", "name"):
        if str_key in index:
            val = index[str_key]
            if not isinstance(val, str) or not val.strip():
                errors.append(f"'{str_key}' must be a non-empty string")

    if "dependencies" in index:
        deps = index["dependencies"]
        if not isinstance(deps, dict):
            errors.append("'dependencies' must be a JSON object")
        else:
            for k, v in deps.items():
                if not isinstance(k, str) or not isinstance(v, str) or not v.strip():
                    errors.append(f"dependencies[{k!r}] must map string key to non-empty string version")
            if "minecraft" not in deps:
                warnings.append("'dependencies' does not include 'minecraft'")

    files = index.get("files")
    if "files" not in index:
        return errors, warnings
    if not isinstance(files, list):
        errors.append("'files' must be a JSON array")
        return errors, warnings

    seen_exact: set[str] = set()
    seen_lower: dict[str, str] = {}

    for i, entry in enumerate(files):
        label = f"files[{i}]"
        if not isinstance(entry, dict):
            errors.append(f"{label}: entry must be a JSON object")
            continue

        path = entry.get("path")
        if not isinstance(path, str):
            errors.append(f"{label}: missing or non-string 'path'")
        else:
            path_err = is_safe_relative_path(path)
            if path_err:
                errors.append(f"{label} ({path!r}): invalid path ({path_err})")
            else:
                label = f"files[{i}] ({path})"
                if path in seen_exact:
                    errors.append(f"{label}: duplicate path")
                else:
                    seen_exact.add(path)
                    low = path.lower()
                    if low in seen_lower:
                        warnings.append(
                            f"{label}: case-insensitive duplicate of '{seen_lower[low]}'"
                        )
                    else:
                        seen_lower[low] = path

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
        else:
            for url_idx, url in enumerate(downloads):
                if not isinstance(url, str) or not url.strip():
                    errors.append(f"{label}: downloads[{url_idx}] must be a non-empty URL string")
                    continue
                try:
                    parsed = urlparse(url)
                except ValueError as exc:
                    errors.append(f"{label}: downloads[{url_idx}] invalid URL '{url}' ({exc})")
                    continue
                if parsed.scheme not in ("http", "https") or not parsed.netloc:
                    errors.append(f"{label}: downloads[{url_idx}] invalid URL '{url}' (expected http/https URL)")
                else:
                    if parsed.scheme == "http":
                        warnings.append(f"{label}: downloads[{url_idx}] uses insecure http:// scheme")
                    host = (parsed.hostname or "").lower()
                    if host and host not in TRUSTED_DOWNLOAD_HOSTS:
                        warnings.append(
                            f"{label}: downloads[{url_idx}] host '{host}' is outside trusted hosts "
                            f"({', '.join(sorted(TRUSTED_DOWNLOAD_HOSTS))})"
                        )

        env = entry.get("env")
        if env is not None:
            if not isinstance(env, dict):
                errors.append(f"{label}: 'env' must be a JSON object")
            else:
                for side in ("client", "server"):
                    if side in env and (not isinstance(env[side], str) or env[side] not in VALID_ENV_VALUES):
                        errors.append(
                            f"{label}: env.{side} must be one of {sorted(VALID_ENV_VALUES)} "
                            f"(got {env[side]!r})"
                        )

    return errors, warnings


def validate_archive(target: Path) -> tuple[object | None, list[str], list[str]]:
    """Validate .mrpack zip structure without extracting anything."""
    errors: list[str] = []
    warnings: list[str] = []

    with zipfile.ZipFile(target, "r") as zf:
        # Check member paths for zip-slip / unsafe archive paths.
        infos = zf.infolist()
        names = [info.filename for info in infos]
        if len(infos) > MAX_ARCHIVE_ENTRIES:
            errors.append(
                f"archive has too many entries ({len(infos)} > {MAX_ARCHIVE_ENTRIES})"
            )
        total_uncompressed = sum(max(0, info.file_size) for info in infos)
        if total_uncompressed > MAX_ARCHIVE_UNCOMPRESSED_BYTES:
            errors.append(
                f"archive uncompressed size is too large "
                f"({total_uncompressed} bytes > {MAX_ARCHIVE_UNCOMPRESSED_BYTES})"
            )
        oversize = [
            info.filename
            for info in infos
            if info.file_size > MAX_ARCHIVE_ENTRY_BYTES
        ]
        if oversize:
            errors.append(
                f"archive member exceeds size limit: {oversize[0]!r} "
                f"(> {MAX_ARCHIVE_ENTRY_BYTES} bytes)"
            )
        if len(set(names)) != len(names):
            errors.append("archive contains duplicate member names")
        seen_lower: set[str] = set()
        dup_ci: set[str] = set()
        for member in names:
            key = member.lower()
            if key in seen_lower:
                dup_ci.add(member)
            seen_lower.add(key)
        if dup_ci:
            warnings.append(
                f"archive contains case-insensitive duplicate member name(s): {sorted(dup_ci)[0]!r}"
            )
        for member in names:
            check_name = member.rstrip("/")
            if not check_name:
                continue
            path_err = is_safe_relative_path(check_name)
            if path_err:
                errors.append(f"archive member {member!r}: unsafe path ({path_err})")

        corrupt = None
        if (
            len(infos) <= MAX_ARCHIVE_ENTRIES
            and total_uncompressed <= MAX_ARCHIVE_UNCOMPRESSED_BYTES
            and not oversize
        ):
            actual_total = 0
            for info in infos:
                if info.is_dir():
                    continue
                member_read = 0
                try:
                    with zf.open(info, "r") as fh:
                        while True:
                            chunk = fh.read(65536)
                            if not chunk:
                                break
                            member_read += len(chunk)
                            actual_total += len(chunk)
                            if member_read > MAX_ARCHIVE_ENTRY_BYTES:
                                errors.append(
                                    f"archive member exceeds actual size limit: {info.filename!r} "
                                    f"(> {MAX_ARCHIVE_ENTRY_BYTES} bytes)"
                                )
                                break
                            if actual_total > MAX_ARCHIVE_UNCOMPRESSED_BYTES:
                                errors.append(
                                    f"archive actual uncompressed size exceeds limit "
                                    f"(> {MAX_ARCHIVE_UNCOMPRESSED_BYTES} bytes)"
                                )
                                break
                except zipfile.BadZipFile:
                    corrupt = info.filename
                    break
                if member_read > MAX_ARCHIVE_ENTRY_BYTES or actual_total > MAX_ARCHIVE_UNCOMPRESSED_BYTES:
                    break
        if corrupt is not None:
            errors.append(f"archive CRC integrity check failed on member '{corrupt}'")

        if "modrinth.index.json" not in names:
            errors.append("modrinth.index.json not found in archive")
            return None, errors, warnings

        index_info = zf.getinfo("modrinth.index.json")
        if index_info.file_size > MAX_INDEX_BYTES:
            errors.append(
                f"modrinth.index.json exceeds size limit "
                f"(> {MAX_INDEX_BYTES} bytes)"
            )
            return None, errors, warnings
        with zf.open(index_info, "r") as fh:
            raw_index = fh.read(MAX_INDEX_BYTES + 1)
        if len(raw_index) > MAX_INDEX_BYTES:
            errors.append(
                f"modrinth.index.json exceeds actual size limit "
                f"(> {MAX_INDEX_BYTES} bytes)"
            )
            return None, errors, warnings
        index = json.loads(raw_index.decode("utf-8-sig"))
        idx_errors, idx_warnings = validate_index(index)
        errors.extend(idx_errors)
        warnings.extend(idx_warnings)
        return index, errors, warnings


def _configure_stdio() -> None:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(errors="replace")
            except (OSError, ValueError):
                pass


def main(argv: Iterable[str] | None = None) -> int:
    _configure_stdio()
    parser = argparse.ArgumentParser(
        description="Validate a Modrinth .mrpack archive or modrinth.index.json (read-only)."
    )
    parser.add_argument("target", type=Path, help="Path to .mrpack archive or modrinth.index.json")
    parser.add_argument(
        "--strict",
        action="store_true",
        help="Return non-zero exit code on warnings as well as errors",
    )
    parser.add_argument(
        "--errors-only",
        action="store_true",
        help="Omit warning lines from output (still counted in summary)",
    )
    parser.add_argument(
        "--max-items",
        type=int,
        default=30,
        help="Max error/warning entries to emit (default: 30, 0=unlimited)",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Emit compact machine-readable JSON output",
    )
    args = parser.parse_args(list(argv) if argv is not None else None)

    if not args.target.is_file():
        print(f"ERROR: file not found: {args.target}", file=sys.stderr)
        return 1

    try:
        if args.target.suffix.lower() == ".json":
            index = json.loads(args.target.read_text(encoding="utf-8-sig"))
            errors, warnings = validate_index(index)
        else:
            index, errors, warnings = validate_archive(args.target)
    except (zipfile.BadZipFile, json.JSONDecodeError, ValueError, UnicodeDecodeError, OSError) as exc:
        print(f"ERROR: failed to read {args.target}: {exc}", file=sys.stderr)
        return 1

    file_count = (
        len(index.get("files", []))
        if isinstance(index, dict) and isinstance(index.get("files"), list)
        else 0
    )
    shown_warnings = [] if args.errors_only else warnings
    limit = args.max_items if args.max_items > 0 else None
    out_errors = errors[:limit] if limit else errors
    out_warnings = shown_warnings[:limit] if limit else shown_warnings
    omitted_e = len(errors) - len(out_errors)
    omitted_w = len(shown_warnings) - len(out_warnings)

    if args.json:
        payload: dict[str, object] = {
            "target": args.target.name,
            "file_count": file_count,
            "error_count": len(errors),
            "warning_count": len(warnings),
            "errors": out_errors,
            "warnings": out_warnings,
        }
        if omitted_e or omitted_w:
            payload["omitted"] = {"errors": omitted_e, "warnings": omitted_w}
        print(json.dumps(payload, separators=(",", ":")))
    else:
        for err in out_errors:
            print(f"[ERROR] {err}")
        if omitted_e:
            print(f"... (+{omitted_e} more error(s))")
        for warn in out_warnings:
            print(f"[WARNING] {warn}")
        if omitted_w:
            print(f"... (+{omitted_w} more warning(s))")
        print(
            f"Validated {args.target.name}: {file_count} files[] entry/entries, "
            f"{len(errors)} error(s), {len(warnings)} warning(s)."
        )
    if errors or (args.strict and warnings):
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
