#!/usr/bin/env python3
"""One-shot read-only Fabric modpack triage runner for `/fabcrash auto`.

Runs all applicable fabcrash checks in the target directory in a single call
and emits one compact JSON summary capped by --max-chars.
"""

from __future__ import annotations

import argparse
import io
import json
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


def _capture_json(fn: Callable[[Iterable[str] | None], int], argv: list[str]) -> dict[str, object]:
    buf = io.StringIO()
    with redirect_stdout(buf):
        rc = fn(argv)
    raw = buf.getvalue().strip()
    try:
        data = json.loads(raw) if raw else {}
    except json.JSONDecodeError:
        data = {"raw": raw[:300]}
    if isinstance(data, dict):
        data["exit_code"] = rc
        return data
    return {"exit_code": rc, "data": data}


def _find_logs(root: Path) -> list[Path]:
    found: list[Path] = []
    for name in ("latest.log", "launcher_log.txt"):
        for cand in (root / name, root / "logs" / name):
            if cand.is_file() and cand not in found:
                found.append(cand)
    crash_dir = root / "crash-reports"
    if crash_dir.is_dir():
        crashes = sorted(crash_dir.glob("*.txt"), key=lambda p: p.stat().st_mtime, reverse=True)
        if crashes:
            found.append(crashes[0])
    hs_errs = sorted(root.glob("hs_err_pid*.log"), key=lambda p: p.stat().st_mtime, reverse=True)
    if hs_errs:
        found.append(hs_errs[0])
    return found


def run_triage(root: Path, mc_version: str | None = None, max_chars: int = 4000) -> dict[str, object]:
    report: dict[str, object] = {"root": str(root)}

    logs = _find_logs(root)
    if logs:
        report["logs"] = [
            _capture_json(parse_log.main, [str(p), "--tail", "8", "--max-hits", "12", "--max-chars", "1200", "--json"])
            for p in logs
        ]

    mods_dir = root / "mods"
    if mods_dir.is_dir():
        argv = [str(mods_dir), "--errors-only", "--max-items", "20", "--json"]
        if mc_version:
            argv.extend(["--mc-version", mc_version])
        report["mods"] = _capture_json(audit_mods.main, argv)

    cfg_targets: list[str] = []
    if (root / "config").is_dir():
        cfg_targets.append(str(root / "config"))
    if (root / "options.txt").is_file():
        cfg_targets.append(str(root / "options.txt"))
    if cfg_targets:
        report["configs"] = _capture_json(audit_configs.main, [*cfg_targets, "--json"])

    packs = sorted(root.glob("*.mrpack"))
    if (root / "modrinth.index.json").is_file():
        packs.append(root / "modrinth.index.json")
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
                if isinstance(sec, dict) and isinstance(sec.get("warnings"), list) and len(sec["warnings"]) > 5:
                    sec["omitted_warnings"] = len(sec["warnings"]) - 5
                    sec["warnings"] = sec["warnings"][:5]
        if _size() > max_chars:
            for item in report.get("logs", []) if isinstance(report.get("logs"), list) else []:
                if isinstance(item, dict) and isinstance(item.get("selected"), list):
                    while _size() > max_chars and item["selected"]:
                        item["selected"].pop()
                        item["omitted_hits"] = int(item.get("omitted_hits", 0)) + 1
    return report


def main(argv: Iterable[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="One-shot read-only Fabric triage runner (compact JSON).")
    parser.add_argument("root", nargs="?", type=Path, default=Path("."), help="Modpack or instance directory (default: .)")
    parser.add_argument("--mc-version", type=str, default=None, help="Optional target Minecraft version")
    parser.add_argument("--max-chars", type=int, default=4000, help="Soft JSON character cap (default: 4000)")
    args = parser.parse_args(list(argv) if argv is not None else None)

    if not args.root.is_dir():
        print(f"ERROR: directory not found: {args.root}", file=sys.stderr)
        return 1

    report = run_triage(args.root, mc_version=args.mc_version, max_chars=max(args.max_chars, 0))
    print(json.dumps(report, separators=(",", ":")))
    return 0


if __name__ == "__main__":
    sys.exit(main())
