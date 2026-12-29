#!/usr/bin/env python3
"""Stream-parse Minecraft Fabric logs, launcher logs, crash reports, and hs_err_pid files.

Preserves exact line numbers, groups exception chains with context, deduplicates
repeated messages, handles huge/truncated/non-UTF-8 logs safely, and separates
confirmed evidence from probable cause.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter, deque
from pathlib import Path
from typing import Iterable

CATEGORY_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    (
        "DEPENDENCY_ERROR",
        re.compile(
            r"(Incompatible mods found!?|ModResolutionException|"
            r"Missing or unsupported mandatory dependencies|is incompatible with|"
            r"requires version|requires\b.*\bwhich is missing!?|Could not find required mod|"
            r"^\s*[-*]\s*(?:Install|Replace|Remove)\s+)",
            re.IGNORECASE,
        ),
    ),
    (
        "MIXIN_FAILURE",
        re.compile(
            r"(MixinApplyError|InvalidInjectionException|InvalidMixinException|"
            r"MixinTransformerError|Critical injection failure|"
            r"@Mixin target .* was not found|InjectionError|Mixin apply .* failed)"
        ),
    ),
    (
        "API_MISMATCH",
        re.compile(
            r"(NoClassDefFoundError|NoSuchMethodError|NoSuchFieldError|"
            r"IncompatibleClassChangeError|AbstractMethodError|LinkageError|"
            r"UnsupportedClassVersionError|ClassNotFoundException)"
        ),
    ),
    (
        "NATIVE_JVM_CRASH",
        re.compile(
            r"(EXCEPTION_ACCESS_VIOLATION|SIGSEGV|SIGABRT|Problematic frame:|"
            r"A fatal error has been detected by the Java Runtime Environment|"
            r"vkCreateDevice)"
        ),
    ),
    (
        "OUT_OF_MEMORY",
        re.compile(
            r"(java\.lang\.OutOfMemoryError|Out of memory|Killed process|"
            r"Could not reserve enough space|GC overhead limit exceeded)",
            re.IGNORECASE,
        ),
    ),
    (
        "ERROR_LINE",
        re.compile(r"(\bERROR\b|\bFATAL\b|Caused by:|Uncaught exception in thread|Exception in thread)"),
    ),
]

NATIVE_LIB_RE = re.compile(
    r"(nvoglv64|nvoglv32|atio6axx|igxelpicd64|igvk64|amdvlk64|amdvlk32|"
    r"vulkan-1\.dll|libGL|libvulkan|libglfw|libopenal)"
)
NATIVE_CRASH_CONTEXT_RE = re.compile(
    r"(^\s*[CJ]\s+\[|Problematic frame|SIGSEGV|SIGABRT|EXCEPTION_ACCESS_VIOLATION|"
    r"\bERROR\b|\bFATAL\b|crash|segfault|access violation|failed)",
    re.IGNORECASE,
)

SHUTDOWN_MARKERS = ("Stopping!", "Client shutdown", "Saved screenshot", "Sound engine stopped")
TIMESTAMP_PREFIX_RE = re.compile(r"^\[\d{2}:\d{2}:\d{2}\]\s*")
HIGH_PRIORITY_CATS = {"DEPENDENCY_ERROR", "MIXIN_FAILURE", "API_MISMATCH", "NATIVE_JVM_CRASH", "OUT_OF_MEMORY"}
WARN_ERROR_LOADING_CLASS_RE = re.compile(r"\bWARN\b.*Error loading class.*ClassNotFoundException")
OSHI_GROUP_PROCESSOR_RE = re.compile(r"Failed retrieving info for group processor")
STACK_TRACE_LINE_RE = re.compile(r"^\s*(?:at\s+|Caused by:|\.\.\.\s+\d+\s+more)")
WARNINGS_FOUND_RE = re.compile(r"Warnings were found!?", re.IGNORECASE)
WARNING_BULLET_RE = re.compile(r"^\s*[-*•]\s+")
UNCAUGHT_EXCEPTION_RE = re.compile(r"(Uncaught exception in thread|Exception in thread)", re.IGNORECASE)
EXCEPTION_CLASS_LINE_RE = re.compile(r"^\s*[\w.$]+(?:Exception|Error)\b")
NON_MOD_FRAME_RE = re.compile(
    r"^\s*at\s+(?:[\w.$]+/)?(?:java\.|javax\.|jdk\.|sun\.|com\.sun\.|"
    r"net\.minecraft\.|net\.fabricmc\.|com\.mojang\.|org\.spongepowered\.|"
    r"org\.lwjgl\.|org\.slf4j\.|org\.apache\.|io\.netty\.|com\.google\.|it\.unimi\.)"
)
STDERR_EXCEPTION_RE = re.compile(r"\[STDERR\]:\s*[\w.$]*(?:Exception|Error)\b")
MAX_WARNINGS_BLOCK_LINES = 50
MAX_UNCAUGHT_TRACE_LINES = 50


def _configure_stdio() -> None:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(errors="replace")
            except (OSError, ValueError):
                pass


def is_high_priority(cat: str, line: str) -> bool:
    return cat in HIGH_PRIORITY_CATS or "Caused by:" in line or bool(UNCAUGHT_EXCEPTION_RE.search(line))


def normalize_for_dedup(line: str) -> str:
    return TIMESTAMP_PREFIX_RE.sub("", line.strip())


def classify_line(line: str, is_hs_err: bool = False) -> str | None:
    if WARN_ERROR_LOADING_CLASS_RE.search(line):
        return None
    for category, pattern in CATEGORY_PATTERNS:
        if pattern.search(line):
            return category
    if NATIVE_LIB_RE.search(line) and (is_hs_err or NATIVE_CRASH_CONTEXT_RE.search(line)):
        return "NATIVE_JVM_CRASH"
    if STDERR_EXCEPTION_RE.search(line):
        return "NON_FATAL"
    return None


def parse_log_file(
    log_path: Path,
    tail: int = 20,
    max_hits: int = 50,
    context_lines: int = 1,
) -> dict:
    """Stream a log file and return structured diagnostic findings.

    High-priority crash lines (dependency, mixin, API mismatch, native/JVM, OOM,
    and 'Caused by:') are always prioritized ahead of ordinary ERROR lines when
    enforcing --max-hits.
    """
    is_hs_err = log_path.name.startswith("hs_err_pid")
    tail_buf: deque[tuple[int, str]] = deque(maxlen=max(tail, 0))
    prev_buf: deque[tuple[int, str]] = deque(maxlen=max(context_lines, 0))

    category_counts: Counter[str] = Counter()
    dedup_counts: Counter[str] = Counter()
    high_hits: list[tuple[int, str, str]] = []
    low_hits: list[tuple[int, str, str]] = []
    included_lines: set[int] = set()
    chain_remaining = 0
    post_context_remaining = 0
    total_lines = 0
    omitted_hits = 0
    last_line = ""
    last_non_empty_line = ""
    saw_normal_shutdown = False
    oshi_pending = 0
    warnings_block_remaining = 0
    uncaught_lines_left = 0
    uncaught_need_exc = False
    uncaught_need_mod_frame = False

    # Cap internal buffers generously to protect memory on huge logs while
    # still preserving high-priority hits even after thousands of noise ERRORs.
    high_cap = max(max_hits * 2, 100) if max_hits > 0 else 0
    low_cap = max(max_hits, 50) if max_hits > 0 else 0

    with log_path.open("r", encoding="utf-8", errors="replace") as fh:
        for lineno, raw_line in enumerate(fh, start=1):
            total_lines = lineno
            line = raw_line.rstrip("\r\n")
            last_line = line
            if line.strip():
                last_non_empty_line = line
            if any(m in line for m in SHUTDOWN_MARKERS):
                saw_normal_shutdown = True
            if tail > 0:
                tail_buf.append((lineno, line))

            if OSHI_GROUP_PROCESSOR_RE.search(line):
                oshi_pending = 2

            cat = classify_line(line, is_hs_err=is_hs_err)
            if (
                cat == "API_MISMATCH"
                and "IncompatibleClassChangeError" in line
                and (oshi_pending > 0 or "oshi" in line.lower())
            ):
                cat = "NON_FATAL"
                oshi_pending = 0

            if WARNINGS_FOUND_RE.search(line):
                cat = "WARNING"
                warnings_block_remaining = MAX_WARNINGS_BLOCK_LINES
            elif warnings_block_remaining > 0:
                if not line.strip() or TIMESTAMP_PREFIX_RE.match(line) or STACK_TRACE_LINE_RE.match(line):
                    warnings_block_remaining = 0
                elif WARNING_BULLET_RE.match(line) and cat is None:
                    cat = "WARNING"
                    warnings_block_remaining -= 1
                else:
                    warnings_block_remaining -= 1

            captured_uncaught = False
            if uncaught_lines_left > 0:
                if not line.strip() or TIMESTAMP_PREFIX_RE.match(line):
                    uncaught_lines_left = 0
                    uncaught_need_exc = False
                    uncaught_need_mod_frame = False
                else:
                    if uncaught_need_exc and EXCEPTION_CLASS_LINE_RE.match(line):
                        if (high_cap == 0 or len(high_hits) < high_cap) and lineno not in included_lines:
                            high_hits.append((lineno, "CHAIN", line))
                            included_lines.add(lineno)
                        uncaught_need_exc = False
                        captured_uncaught = True
                    elif (
                        uncaught_need_mod_frame
                        and line.lstrip().startswith("at ")
                        and not NON_MOD_FRAME_RE.match(line)
                    ):
                        if (high_cap == 0 or len(high_hits) < high_cap) and lineno not in included_lines:
                            high_hits.append((lineno, "CHAIN", line))
                            included_lines.add(lineno)
                        uncaught_need_mod_frame = False
                        captured_uncaught = True
                    uncaught_lines_left -= 1
                    if not uncaught_need_exc and not uncaught_need_mod_frame:
                        uncaught_lines_left = 0

            if cat is not None and not captured_uncaught:
                category_counts[cat] += 1
                norm = normalize_for_dedup(line)
                dedup_counts[norm] += 1

                if dedup_counts[norm] == 1:
                    if is_high_priority(cat, line):
                        if high_cap == 0 or len(high_hits) < high_cap:
                            for plno, pline in prev_buf:
                                if plno not in included_lines and normalize_for_dedup(pline) not in dedup_counts:
                                    high_hits.append((plno, "CTX", pline))
                                    included_lines.add(plno)
                            if lineno not in included_lines:
                                high_hits.append((lineno, cat, line))
                                included_lines.add(lineno)
                            if UNCAUGHT_EXCEPTION_RE.search(line):
                                uncaught_lines_left = MAX_UNCAUGHT_TRACE_LINES
                                uncaught_need_exc = not bool(EXCEPTION_CLASS_LINE_RE.search(line))
                                uncaught_need_mod_frame = True
                            elif "Caused by:" in line or cat in ("MIXIN_FAILURE", "API_MISMATCH"):
                                chain_remaining = 3
                            post_context_remaining = context_lines
                        else:
                            omitted_hits += 1
                    else:
                        if low_cap == 0 or len(low_hits) < low_cap:
                            if lineno not in included_lines:
                                low_hits.append((lineno, cat, line))
                                included_lines.add(lineno)
                        else:
                            omitted_hits += 1
            elif not captured_uncaught and chain_remaining > 0 and line.strip():
                if STACK_TRACE_LINE_RE.match(line):
                    if high_cap == 0 or len(high_hits) < high_cap:
                        if lineno not in included_lines:
                            high_hits.append((lineno, "CHAIN", line))
                            included_lines.add(lineno)
                    chain_remaining -= 1
                else:
                    chain_remaining = 0
            elif not captured_uncaught and post_context_remaining > 0:
                if high_cap == 0 or len(high_hits) < high_cap:
                    if lineno not in included_lines:
                        high_hits.append((lineno, "CTX", line))
                        included_lines.add(lineno)
                post_context_remaining -= 1

            if oshi_pending > 0 and not OSHI_GROUP_PROCESSOR_RE.search(line):
                oshi_pending -= 1

            if context_lines > 0:
                prev_buf.append((lineno, line))

    # Select high-priority entries first (dropping CTX/CHAIN before core lines if needed),
    # then fill any remaining quota with ordinary ERROR_LINE entries.
    if max_hits > 0:
        core_high = [h for h in high_hits if h[1] not in ("CTX", "CHAIN")]
        aux_high = [h for h in high_hits if h[1] in ("CTX", "CHAIN")]
        if len(core_high) >= max_hits:
            chosen = core_high[:max_hits]
            omitted_hits += (len(core_high) - max_hits) + len(aux_high) + len(low_hits)
        else:
            remaining = max_hits - len(core_high)
            kept_aux = aux_high[:remaining]
            omitted_hits += len(aux_high) - len(kept_aux)
            remaining -= len(kept_aux)
            kept_low = low_hits[:remaining]
            omitted_hits += len(low_hits) - len(kept_low)
            chosen = core_high + kept_aux + kept_low
    else:
        chosen = high_hits + low_hits

    selected = sorted(chosen, key=lambda item: item[0])

    if is_hs_err and "NATIVE_JVM_CRASH" not in category_counts:
        category_counts["NATIVE_JVM_CRASH"] = 1

    strong_categories = {
        c for c in category_counts if c in HIGH_PRIORITY_CATS
    }
    normal_shutdown = (
        "Stopping!" in last_non_empty_line
        and not strong_categories
        and not is_hs_err
    )
    possible_silent_exit = (
        log_path.name in ("latest.log", "latestlog.txt", "launcher_log.txt")
        and total_lines > 0
        and not strong_categories
        and not saw_normal_shutdown
        and "Crash report" not in last_line
    )

    return {
        "name": log_path.name,
        "total_lines": total_lines,
        "category_counts": dict(category_counts),
        "dedup_counts": dedup_counts,
        "selected": selected,
        "omitted_hits": omitted_hits,
        "tail": list(tail_buf),
        "is_hs_err": is_hs_err,
        "normal_shutdown": normal_shutdown,
        "possible_silent_exit": possible_silent_exit,
    }


def build_assessment(result: dict) -> dict[str, list[str]]:
    """Separate confirmed evidence, probable cause, contributing factors, and unknowns."""
    counts: dict[str, int] = result["category_counts"]
    confirmed: list[str] = []
    probable: list[str] = []
    contributing: list[str] = []
    unknown: list[str] = []

    if result["is_hs_err"]:
        confirmed.append("File is a JVM native crash dump (hs_err_pid).")
        probable.append("Native library, GPU driver, or JVM-level fault (often hardware/driver-specific).")
    if "DEPENDENCY_ERROR" in counts:
        confirmed.append(f"Fabric dependency/compatibility error lines detected ({counts['DEPENDENCY_ERROR']}).")
        probable.append("Missing required mod, incompatible version range, or declared breaks/conflicts.")
    if "MIXIN_FAILURE" in counts:
        confirmed.append(f"Mixin injection/application failure lines detected ({counts['MIXIN_FAILURE']}).")
        probable.append("Mod bytecode target mismatch (MC/mod version mismatch) or overlapping mixins.")
    if "API_MISMATCH" in counts:
        confirmed.append(f"JVM linkage/API mismatch errors detected ({counts['API_MISMATCH']}).")
        probable.append("Installed mod built against a different Minecraft, Fabric API, or library version.")
    if "NATIVE_JVM_CRASH" in counts and not result["is_hs_err"]:
        confirmed.append(f"Native/JVM crash signatures detected ({counts['NATIVE_JVM_CRASH']}).")
        probable.append("GPU driver, native library (OpenGL/Vulkan/GLFW/OpenAL), or JVM crash.")
    if "OUT_OF_MEMORY" in counts:
        confirmed.append(f"Out-of-memory signatures detected ({counts['OUT_OF_MEMORY']}).")
        probable.append("Insufficient heap/native memory allocation or memory leak.")

    if result.get("normal_shutdown"):
        confirmed.append("Game exited normally (log ended with 'Stopping!' and no crash signatures).")
        if "WARNING" in counts:
            contributing.append(f"Fabric warning lines detected ({counts['WARNING']}); non-fatal.")
        if "NON_FATAL" in counts:
            contributing.append(f"Non-fatal warnings/errors detected ({counts['NON_FATAL']}).")
        if "ERROR_LINE" in counts:
            contributing.append(f"Other ERROR/FATAL/exception lines present ({counts['ERROR_LINE']}) are non-fatal (game exited normally).")
    else:
        if "WARNING" in counts:
            contributing.append(f"Fabric warning lines detected ({counts['WARNING']}); non-fatal.")
        if "NON_FATAL" in counts:
            contributing.append(f"Non-fatal warnings/errors detected ({counts['NON_FATAL']}).")
        if "ERROR_LINE" in counts:
            if probable:
                contributing.append(f"Additional ERROR/FATAL/Caused-by lines present ({counts['ERROR_LINE']}); check chain order.")
            else:
                confirmed.append(f"ERROR/FATAL/exception lines present ({counts['ERROR_LINE']}).")
                unknown.append("No high-confidence Fabric failure signature matched; inspect selected lines and tail manually.")

    if result["possible_silent_exit"]:
        contributing.append("Log ended without a normal shutdown marker (possible silent exit, truncated log, OOM kill, or native crash).")

    if not confirmed and not probable and not contributing:
        unknown.append("No actionable crash signatures found in this file.")

    unknown.append("Do not automatically blame the last mod mentioned in a log without matching stack/mixin evidence.")
    return {
        "confirmed": confirmed,
        "probable": probable,
        "contributing": contributing,
        "unknown": unknown,
    }


def _trim_json_payload(payload: dict, max_chars: int) -> str:
    out = json.dumps(payload, separators=(",", ":"))
    if max_chars <= 0 or len(out) <= max_chars:
        return out

    # Drop tail lines first.
    while payload.get("tail") and len(json.dumps(payload, separators=(",", ":"))) > max_chars:
        payload["tail"].pop(0)

    # Drop lowest-priority selected items before touching high-priority crash causes.
    def _drop_one_selected(predicate) -> bool:
        selected: list[dict] = payload["selected"]
        for idx in range(len(selected) - 1, -1, -1):
            if predicate(selected[idx]):
                selected.pop(idx)
                payload["omitted_hits"] = int(payload["omitted_hits"]) + 1
                return True
        return False

    while len(json.dumps(payload, separators=(",", ":"))) > max_chars:
        if _drop_one_selected(lambda it: it["tag"] in ("CTX", "CHAIN")):
            continue
        if _drop_one_selected(lambda it: not is_high_priority(str(it["tag"]), str(it["text"]))):
            continue
        if _drop_one_selected(lambda _it: True):
            continue
        break

    return json.dumps(payload, separators=(",", ":"))


def main(argv: Iterable[str] | None = None) -> int:
    _configure_stdio()
    parser = argparse.ArgumentParser(
        description=(
            "Extract actionable lines, exception chains, and tail context from "
            "latest.log, latestlog.txt, launcher_log.txt, crash reports, or hs_err_pid logs."
        )
    )
    parser.add_argument("log_file", type=Path, help="Path to log file or crash report")
    parser.add_argument("--tail", type=int, default=10, help="Number of tail lines to include (default: 10)")
    parser.add_argument("--max-hits", type=int, default=25, help="Maximum selected lines to print (default: 25)")
    parser.add_argument("--context", type=int, default=1, help="Context lines around matched errors (default: 1)")
    parser.add_argument("--max-chars", type=int, default=4000, help="Soft character cap for output (default: 4000, 0=unlimited)")
    parser.add_argument("--lines", type=str, default=None, help="Read exact line range START-END (drill-down mode)")
    parser.add_argument("--json", action="store_true", help="Emit compact machine-readable JSON output")
    args = parser.parse_args(list(argv) if argv is not None else None)

    if not args.log_file.is_file():
        print(f"ERROR: log file not found: {args.log_file}", file=sys.stderr)
        return 1

    if args.lines:
        m = re.fullmatch(r"(\d+)-(\d+)", args.lines.strip())
        if not m or int(m.group(1)) < 1 or int(m.group(2)) < int(m.group(1)):
            print(f"ERROR: invalid --lines range '{args.lines}' (expected START-END)", file=sys.stderr)
            return 1
        start, end = int(m.group(1)), int(m.group(2))
        sliced: list[dict[str, object]] = []
        try:
            with args.log_file.open("r", encoding="utf-8", errors="replace") as fh:
                for lineno, raw_line in enumerate(fh, start=1):
                    if lineno > end:
                        break
                    if lineno >= start:
                        sliced.append({"line": lineno, "text": raw_line.rstrip("\r\n")})
        except OSError as exc:
            print(f"ERROR: failed to read {args.log_file}: {exc}", file=sys.stderr)
            return 1
        if args.json:
            print(json.dumps({"name": args.log_file.name, "range": f"{start}-{end}", "lines": sliced}, separators=(",", ":")))
        else:
            for item in sliced:
                print(f"L{item['line']}: {item['text']}")
        return 0

    try:
        result = parse_log_file(
            args.log_file,
            tail=max(args.tail, 0),
            max_hits=max(args.max_hits, 0),
            context_lines=max(args.context, 0),
        )
    except OSError as exc:
        print(f"ERROR: failed to read {args.log_file}: {exc}", file=sys.stderr)
        return 1

    total_matches = sum(result["category_counts"].values())
    assessment = build_assessment(result)
    dedup_counts: Counter[str] = result["dedup_counts"]

    if args.json:
        payload = {
            "name": result["name"],
            "total_lines": result["total_lines"],
            "matched_lines": total_matches,
            "category_counts": result["category_counts"],
            "is_hs_err": result["is_hs_err"],
            "normal_shutdown": result["normal_shutdown"],
            "possible_silent_exit": result["possible_silent_exit"],
            "assessment": assessment,
            "selected": [
                {
                    "line": lineno,
                    "tag": tag,
                    "text": line,
                    "repeats": dedup_counts.get(normalize_for_dedup(line), 1)
                    if tag not in ("CTX", "CHAIN")
                    else 1,
                }
                for lineno, tag, line in result["selected"]
            ],
            "omitted_hits": result["omitted_hits"],
            "tail": [{"line": lineno, "text": line} for lineno, line in result["tail"]],
        }
        print(_trim_json_payload(payload, args.max_chars))
        return 0

    def _render_text(selected_items: list[tuple[int, str, str]], tail_items: list[tuple[int, str]], omitted: int) -> str:
        lines_out: list[str] = [f"== {result['name']} ({result['total_lines']} lines, {total_matches} matched line(s)) =="]
        lines_out.append("--- Assessment ---")
        for label, key in (
            ("Confirmed evidence", "confirmed"),
            ("Probable cause", "probable"),
            ("Possible contributing factors", "contributing"),
            ("Unknown / caution", "unknown"),
        ):
            for item in assessment[key]:
                lines_out.append(f"  - {label}: {item}")

        if selected_items:
            lines_out.append("--- Actionable Lines (deduplicated) ---")
            for lineno, tag, line in selected_items:
                norm = normalize_for_dedup(line)
                repeats = dedup_counts.get(norm, 1) if tag not in ("CTX", "CHAIN") else 1
                suffix = f"  [x{repeats}]" if repeats > 1 else ""
                lines_out.append(f"L{lineno} [{tag}]: {line}{suffix}")
            if omitted > 0:
                lines_out.append(f"... ({omitted} additional matching line(s) omitted; increase --max-hits to view)")

        if tail_items:
            lines_out.append(f"--- Tail (last {len(tail_items)} lines) ---")
            for lineno, line in tail_items:
                lines_out.append(f"L{lineno}: {line}")
        return "\n".join(lines_out)

    sel_items = list(result["selected"])
    tail_items = list(result["tail"])
    omitted_count = int(result["omitted_hits"])
    rendered = _render_text(sel_items, tail_items, omitted_count)
    if args.max_chars > 0 and len(rendered) > args.max_chars:
        while tail_items and len(rendered) > args.max_chars:
            tail_items.pop(0)
            rendered = _render_text(sel_items, tail_items, omitted_count)
        for pred in (
            lambda it: it[1] in ("CTX", "CHAIN"),
            lambda it: not is_high_priority(it[1], it[2]),
            lambda _it: True,
        ):
            while len(rendered) > args.max_chars:
                removed = False
                for idx in range(len(sel_items) - 1, -1, -1):
                    if pred(sel_items[idx]):
                        sel_items.pop(idx)
                        omitted_count += 1
                        removed = True
                        break
                if not removed:
                    break
                rendered = _render_text(sel_items, tail_items, omitted_count)
        if len(rendered) > args.max_chars:
            rendered = rendered[: args.max_chars].rstrip() + "\n... [truncated; use --lines START-END to drill down]"
    print(rendered)

    return 0


if __name__ == "__main__":
    sys.exit(main())
