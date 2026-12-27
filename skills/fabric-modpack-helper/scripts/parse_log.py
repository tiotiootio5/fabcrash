#!/usr/bin/env python3
"""Extract the actionable core from Minecraft Fabric logs and crash reports."""

import argparse
import re
import sys
from pathlib import Path

ACTIONABLE_RE = re.compile(
    r"(\bERROR\b|\bFATAL\b|Caused by:|MixinApplyError|InvalidInjectionException|"
    r"NoClassDefFoundError|NoSuchMethodError|NoSuchFieldError|"
    r"Incompatible mods found|ModResolutionException|"
    r"EXCEPTION_ACCESS_VIOLATION|SIGSEGV|Problematic frame:|OutOfMemoryError)"
)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Extract ERROR/FATAL, Caused by, Mixin/API errors, and tail lines from a log file."
    )
    parser.add_argument("log_file", type=Path, help="Path to latest.log, launcher_log.txt, or crash report")
    parser.add_argument("--tail", type=int, default=20, help="Number of tail lines to include (default: 20)")
    parser.add_argument("--max-hits", type=int, default=50, help="Maximum matching lines to print (default: 50)")
    args = parser.parse_args()

    if not args.log_file.is_file():
        print(f"ERROR: log file not found: {args.log_file}", file=sys.stderr)
        return 1

    lines = args.log_file.read_text(encoding="utf-8", errors="replace").splitlines()
    hits: list[tuple[int, str]] = []
    for lineno, line in enumerate(lines, start=1):
        if ACTIONABLE_RE.search(line):
            hits.append((lineno, line))

    print(f"== {args.log_file.name} ({len(lines)} lines, {len(hits)} actionable match(es)) ==")
    if hits:
        print("--- Actionable Lines ---")
        for lineno, line in hits[: args.max_hits]:
            print(f"L{lineno}: {line}")
        if len(hits) > args.max_hits:
            print(f"... ({len(hits) - args.max_hits} more matching line(s) omitted)")

    if args.tail > 0 and lines:
        start = max(1, len(lines) - args.tail + 1)
        print(f"--- Tail (last {min(args.tail, len(lines))} lines) ---")
        for lineno, line in enumerate(lines[start - 1 :], start=start):
            print(f"L{lineno}: {line}")

    return 0


if __name__ == "__main__":
    sys.exit(main())
