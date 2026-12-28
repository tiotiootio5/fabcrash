#!/usr/bin/env python3
"""One-shot read-only Fabric modpack triage runner for `/fabcrash auto`.

Runs all applicable fabcrash checks in the target directory in a single call
and emits one compact JSON summary capped by --max-chars.
"""

from __future__ import annotations

import argparse
import io
import json
import re
import sys
from contextlib import redirect_stdout
from pathlib import Path
from typing import Callable, Iterable

SCRIPTS_DIR = Path(__file__).resolve().parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import audit_configs  # noqa: E402
import audit_mods  # noqa: E402
import check_mrpack  # noqa: E402
import parse_log  # noqa: E402

MC_LOADER_RE = re.compile(r"Loading Minecraft\s+([^\s]+)\s+with Fabric Loader\s+([^\s]+)")
MC_HEADER_RE = re.compile(r"Minecraft Version:\s*([^\s,]+)")
LOADER_MODLIST_RE = re.compile(r"^\s*(?:\[\d{2}:\d{2}:\d{2}\]\s*\[[^\]]+\]:\s*)?-\s+fabricloader\s+([^\s]+)")
JAVA_MODLIST_RE = re.compile(r"^\s*(?:\[\d{2}:\d{2}:\d{2}\]\s*\[[^\]]+\]:\s*)?-\s+java\s+(\d+(?:\.\d+)*)")
JAVA_HEADER_RE = re.compile(r"(?:Java Version:\s*|Java is [^,]+,\s*version\s*|JRE version:[^(]+\()(\d+(?:\.\d+)*)")


def _detect_versions_from_logs(logs: list[Path], max_lines: int = 500) -> dict[str, str]:
    """Extract mc_version, loader_version, and java_version from log headers."""
    detected: dict[str, str] = {}
    for log_path in logs:
        if len(detected) == 3:
            break
        try:
            with log_path.open("r", encoding="utf-8", errors="replace") as fh:
                for idx, raw_line in enumerate(fh):
                    if idx >= max_lines or len(detected) == 3:
                        break
                    line = raw_line.rstrip("\r\n")
                    if "mc_version" not in detected or "loader_version" not in detected:
                        m = MC_LOADER_RE.search(line)
                        if m:
                            detected.setdefault("mc_version", m.group(1))
                            detected.setdefault("loader_version", m.group(2))
                    if "mc_version" not in detected:
                        m = MC_HEADER_RE.search(line)
                        if m:
                            detected["mc_version"] = m.group(1)
                    if "loader_version" not in detected:
                        m = LOADER_MODLIST_RE.search(line)
                        if m:
                            detected["loader_version"] = m.group(1)
                    if "java_version" not in detected:
                        m = JAVA_MODLIST_RE.search(line) or JAVA_HEADER_RE.search(line)
                        if m:
                            detected["java_version"] = m.group(1)
        except OSError:
            continue
    return detected


def _capture_json(fn: Callable[[Iterable[str] | None], int], argv: list[str]) -> dict[str, object]:
    buf = io.StringIO()
    try:
        with redirect_stdout(buf):
            rc = fn(argv)
    except Exception as exc:
        return {
            "error": f"{type(exc).__name__}: {exc}",
            "exit_code": 1,
        }
    raw = buf.getvalue().strip()
    try:
        data = json.loads(raw) if raw else {}
    except json.JSONDecodeError:
        data = {"raw": raw[:300]}
    if isinstance(data, dict):
        data["exit_code"] = rc
        return data
    return {"exit_code": rc, "data": data}


def _configure_stdio() -> None:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(errors="replace")
            except (OSError, ValueError):
                pass


def _candidate_game_roots(root: Path) -> list[Path]:
    """Return game roots including launcher wrapper directories (.minecraft / minecraft)."""
    roots = [root]
    for sub in (".minecraft", "minecraft"):
        cand = root / sub
        if cand.is_dir():
            roots.append(cand)
    return roots


def _find_logs(roots: list[Path]) -> list[Path]:
    found: list[Path] = []
    for base in roots:
        for name in ("latest.log", "latestlog.txt", "launcher_log.txt"):
            for cand in (base / name, base / "logs" / name):
                if cand.is_file() and cand not in found:
                    found.append(cand)
        crash_dir = base / "crash-reports"
        if crash_dir.is_dir():
            try:
                crashes = sorted(
                    (p for p in crash_dir.glob("*.txt") if p.is_file()),
                    key=lambda p: p.stat().st_mtime,
                    reverse=True,
                )
            except OSError:
                crashes = []
            if crashes and crashes[0] not in found:
                found.append(crashes[0])
        try:
            hs_errs = sorted(
                (p for p in base.glob("hs_err_pid*.log") if p.is_file()),
                key=lambda p: p.stat().st_mtime,
                reverse=True,
            )
        except OSError:
            hs_errs = []
        if hs_errs and hs_errs[0] not in found:
            found.append(hs_errs[0])
    return found


def _trim_list_section(sec: dict[str, object], list_key: str, omitted_key: str, size_fn: Callable[[], int], max_chars: int) -> None:
    items = sec.get(list_key)
    if not isinstance(items, list):
        return
    while size_fn() > max_chars and items:
        items.pop()
        sec[omitted_key] = int(sec.get(omitted_key, 0)) + 1


def run_triage(
    root: Path,
    mc_version: str | None = None,
    max_chars: int = 4000,
    java_version: str | None = None,
    loader_version: str | None = None,
) -> dict[str, object]:
    roots = _candidate_game_roots(root)
    game_root = next((r for r in roots if (r / "mods").is_dir() or (r / "config").is_dir() or (r / "options.txt").is_file()), root)
    report: dict[str, object] = {"root": str(root)}
    if game_root != root:
        report["game_root"] = str(game_root)

    logs = _find_logs(roots)
    detected = _detect_versions_from_logs(logs) if logs else {}
    if detected:
        report["detected"] = detected

    eff_mc = mc_version or detected.get("mc_version")
    eff_loader = loader_version or detected.get("loader_version")
    eff_java = java_version or detected.get("java_version")

    if logs:
        report["logs"] = [
            _capture_json(parse_log.main, [str(p), "--tail", "8", "--max-hits", "40", "--max-chars", "3600", "--json"])
            for p in logs
        ]
        for log_path, item in zip(logs, report["logs"]):
            if isinstance(item, dict) and int(item.get("omitted_hits", 0)) > 0:
                item["omitted_note"] = (
                    f"{int(item['omitted_hits'])} line(s) omitted; run: "
                    f"python3 skills/fabcrash/scripts/parse_log.py \"{log_path}\" --max-hits 0 --max-chars 0 --json"
                )

    mods_dir = game_root / "mods"
    if mods_dir.is_dir():
        argv = [str(mods_dir), "--errors-only", "--max-items", "20", "--json"]
        if eff_mc:
            argv.extend(["--mc-version", eff_mc])
        if eff_loader:
            argv.extend(["--loader-version", eff_loader])
        if eff_java:
            argv.extend(["--java-version", eff_java])
        report["mods"] = _capture_json(audit_mods.main, argv)

    cfg_targets: list[str] = []
    if (game_root / "config").is_dir():
        cfg_targets.append(str(game_root / "config"))
    if (game_root / "options.txt").is_file():
        cfg_targets.append(str(game_root / "options.txt"))
    if cfg_targets:
        report["configs"] = _capture_json(audit_configs.main, [*cfg_targets, "--json"])

    packs: list[Path] = []
    for base in roots:
        packs.extend(sorted(base.glob("*.mrpack")))
        if (base / "modrinth.index.json").is_file():
            packs.append(base / "modrinth.index.json")
    if packs:
        report["mrpack"] = [
            _capture_json(check_mrpack.main, [str(p), "--errors-only", "--max-items", "15", "--json"])
            for p in packs[:2]
        ]

    report["found_any"] = any(k in report for k in ("logs", "mods", "configs", "mrpack"))
    if max_chars > 0:
        # Trim verbose lists progressively while keeping valid, structured JSON.
        def _size() -> int:
            return len(json.dumps(report, separators=(",", ":")))

        if _size() > max_chars:
            report["truncated"] = True
            for item in report.get("logs", []) if isinstance(report.get("logs"), list) else []:
                if isinstance(item, dict):
                    item.pop("tail", None)
        if _size() > max_chars:
            for key in ("configs", "mods"):
                sec = report.get(key)
                if isinstance(sec, dict):
                    _trim_list_section(sec, "warnings", "omitted_warnings", _size, max_chars)
        if _size() > max_chars:
            log_items = report.get("logs", []) if isinstance(report.get("logs"), list) else []
            for log_idx, item in enumerate(log_items):
                if isinstance(item, dict) and isinstance(item.get("selected"), list):
                    log_path = logs[log_idx] if log_idx < len(logs) else Path(str(item.get("name", "latest.log")))
                    # Drop CTX/CHAIN and ordinary ERROR_LINE entries before high-priority causes.
                    for pred in (
                        lambda it: it.get("tag") in ("CTX", "CHAIN"),
                        lambda it: not parse_log.is_high_priority(str(it.get("tag", "")), str(it.get("text", ""))),
                        lambda _it: True,
                    ):
                        while _size() > max_chars:
                            removed = False
                            for idx in range(len(item["selected"]) - 1, -1, -1):
                                if pred(item["selected"][idx]):
                                    item["selected"].pop(idx)
                                    item["omitted_hits"] = int(item.get("omitted_hits", 0)) + 1
                                    item["omitted_note"] = (
                                        f"{item['omitted_hits']} line(s) omitted; run: "
                                        f"python3 skills/fabcrash/scripts/parse_log.py \"{log_path}\" --max-hits 0 --max-chars 0 --json"
                                    )
                                    removed = True
                                    break
                            if not removed:
                                break
        if _size() > max_chars:
            sec = report.get("mods")
            if isinstance(sec, dict):
                _trim_list_section(sec, "messages", "omitted_messages", _size, max_chars)
        if _size() > max_chars:
            sec = report.get("configs")
            if isinstance(sec, dict):
                _trim_list_section(sec, "errors", "omitted_errors", _size, max_chars)
        if _size() > max_chars:
            for item in report.get("mrpack", []) if isinstance(report.get("mrpack"), list) else []:
                if isinstance(item, dict):
                    _trim_list_section(item, "errors", "omitted_errors", _size, max_chars)
                    _trim_list_section(item, "messages", "omitted_messages", _size, max_chars)
    return report


def main(argv: Iterable[str] | None = None) -> int:
    _configure_stdio()
    parser = argparse.ArgumentParser(description="One-shot read-only Fabric triage runner (compact JSON).")
    parser.add_argument("root", nargs="?", type=Path, default=Path("."), help="Modpack or instance directory (default: .)")
    parser.add_argument("--mc-version", type=str, default=None, help="Optional target Minecraft version (overrides log detection)")
    parser.add_argument("--loader-version", type=str, default=None, help="Optional Fabric Loader version (overrides log detection)")
    parser.add_argument("--java-version", type=str, default=None, help="Optional Java version (overrides log detection)")
    parser.add_argument("--max-chars", type=int, default=4000, help="Soft JSON character cap (default: 4000)")
    args = parser.parse_args(list(argv) if argv is not None else None)

    if not args.root.is_dir():
        print(f"ERROR: directory not found: {args.root}", file=sys.stderr)
        return 1

    report = run_triage(
        args.root,
        mc_version=args.mc_version,
        max_chars=max(args.max_chars, 0),
        java_version=args.java_version,
        loader_version=args.loader_version,
    )
    print(json.dumps(report, separators=(",", ":")))
    return 0


if __name__ == "__main__":
    sys.exit(main())
