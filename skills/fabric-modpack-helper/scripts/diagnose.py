#!/usr/bin/env python3
"""Classify Minecraft Fabric logs, crash reports, and JVM hs_err_pid files."""

import argparse
import re
import sys
from pathlib import Path

PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    (
        "DEPENDENCY_ERROR",
        re.compile(
            r"(Incompatible mods found!|ModResolutionException|Requires version|"
            r"Missing or unsupported mandatory dependencies|is incompatible with)",
            re.IGNORECASE,
        ),
    ),
    (
        "API_MISMATCH",
        re.compile(
            r"(NoClassDefFoundError|NoSuchMethodError|NoSuchFieldError|"
            r"IncompatibleClassChangeError|AbstractMethodError|LinkageError)"
        ),
    ),
    (
        "MIXIN_FAILURE",
        re.compile(
            r"(MixinApplyError|InvalidInjectionException|MixinTransformerError|"
            r"Critical injection failure|@Mixin target .* was not found)"
        ),
    ),
    (
        "NATIVE_GPU_CRASH",
        re.compile(
            r"(EXCEPTION_ACCESS_VIOLATION|SIGSEGV|Problematic frame:|"
            r"nvoglv64|atio6axx|igxelpicd64|libGL|libvulkan|libglfw|libopenal)"
        ),
    ),
    (
        "OUT_OF_MEMORY",
        re.compile(r"(java\.lang\.OutOfMemoryError|Out of memory|Killed process)"),
    ),
    (
        "MOD_CONFLICT",
        re.compile(r"(Duplicate mod|already registered|conflicting mods|breaks )", re.IGNORECASE),
    ),
]


def iter_log_files(paths: list[Path]) -> list[Path]:
    files: list[Path] = []
    for path in paths:
        if path.is_file():
            files.append(path)
        elif path.is_dir():
            for child in sorted(path.rglob("*")):
                if child.is_file() and (
                    child.suffix.lower() in {".log", ".txt"}
                    or child.name.startswith("hs_err_pid")
                ):
                    files.append(child)
    return files


def scan_file(path: Path, max_per_category: int) -> dict[str, list[tuple[int, str]]]:
    findings: dict[str, list[tuple[int, str]]] = {}
    text = path.read_text(encoding="utf-8", errors="replace")
    lines = text.splitlines()
    for lineno, line in enumerate(lines, start=1):
        for category, pattern in PATTERNS:
            if pattern.search(line):
                bucket = findings.setdefault(category, [])
                if len(bucket) < max_per_category:
                    snippet = line.strip()
                    if len(snippet) > 160:
                        snippet = snippet[:157] + "..."
                    bucket.append((lineno, snippet))

    if path.name.startswith("hs_err_pid") and "NATIVE_GPU_CRASH" not in findings:
        findings.setdefault("NATIVE_GPU_CRASH", []).append((1, "JVM native crash dump detected"))

    if path.name == "latest.log" and lines and not findings:
        last_line = lines[-1]
        if not any(tok in last_line for tok in ("Stopping!", "Saved screenshot", "Client shutdown")):
            findings.setdefault("POSSIBLE_SILENT_EXIT", []).append(
                (len(lines), f"Log ended without normal shutdown marker: {last_line[:120]}")
            )

    return findings


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Classify Fabric modpack crash reports, latest.log, and hs_err_pid logs."
    )
    parser.add_argument("paths", nargs="+", type=Path, help="Log files or directories to scan")
    parser.add_argument(
        "--max-hits",
        type=int,
        default=5,
        help="Maximum matches printed per category per file (default: 5)",
    )
    args = parser.parse_args()

    missing = [p for p in args.paths if not p.exists()]
    if missing:
        for p in missing:
            print(f"ERROR: path not found: {p}", file=sys.stderr)
        return 1

    files = iter_log_files(args.paths)
    matched_files = 0

    for file_path in files:
        findings = scan_file(file_path, args.max_hits)
        if not findings:
            continue
        matched_files += 1
        print(f"== {file_path} ==")
        for category, hits in findings.items():
            for lineno, snippet in hits:
                print(f"  [{category}] L{lineno}: {snippet}")

    print(f"Scanned {len(files)} file(s), {matched_files} with diagnostic matches.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
