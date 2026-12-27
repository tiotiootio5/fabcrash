#!/usr/bin/env python3
"""Scan a Fabric mods/ folder for duplicates, breaks/conflicts, intermediary symbols, and basic red flags."""

import argparse
import json
import re
import struct
import sys
import zipfile
from collections import defaultdict
from pathlib import Path

SYMBOL_RE = re.compile(r"\b(?:class|method|field)_\d+\b")
SUSPICIOUS_CLASS_RE = re.compile(
    r"(serverlist|addserver|featuredserver|webhook|discordwebhook|tokengrab|stealer)",
    re.IGNORECASE,
)
OBFUSCATED_SEGMENT_RE = re.compile(r"^[a-zA-Z]{1,2}$")

CP_FIXED_SIZES = {
    3: 4, 4: 4, 5: 8, 6: 8, 7: 2, 8: 2, 9: 4, 10: 4,
    11: 4, 12: 4, 15: 3, 16: 2, 17: 4, 18: 4, 19: 2, 20: 2,
}


def extract_class_utf8_strings(data: bytes) -> list[str]:
    """Extract UTF-8 entries from a JVM .class constant pool."""
    if len(data) < 10 or data[:4] != b"\xca\xfe\xba\xbe":
        return []
    cp_count = struct.unpack(">H", data[8:10])[0]
    pos = 10
    strings: list[str] = []
    idx = 1
    while idx < cp_count and pos < len(data):
        tag = data[pos]
        pos += 1
        if tag == 1:
            if pos + 2 > len(data):
                break
            length = struct.unpack(">H", data[pos:pos + 2])[0]
            pos += 2
            strings.append(data[pos:pos + length].decode("utf-8", errors="ignore"))
            pos += length
        elif tag in CP_FIXED_SIZES:
            pos += CP_FIXED_SIZES[tag]
            if tag in (5, 6):
                idx += 1
        else:
            break
        idx += 1
    return strings


def load_intermediary_symbols(jar_path: Path) -> set[str]:
    """Load intermediary class_/method_/field_ symbols from a mappings or mapped MC jar."""
    symbols: set[str] = set()
    with zipfile.ZipFile(jar_path, "r") as zf:
        for name in zf.namelist():
            if name.endswith(".tiny"):
                symbols.update(SYMBOL_RE.findall(zf.read(name).decode("utf-8", errors="ignore")))
            elif name.endswith(".class"):
                symbols.update(SYMBOL_RE.findall(name))
                for entry in extract_class_utf8_strings(zf.read(name)):
                    if "_" in entry:
                        symbols.update(SYMBOL_RE.findall(entry))
    return symbols


def read_fabric_mod_json(zf: zipfile.ZipFile) -> dict | None:
    try:
        raw = zf.read("fabric.mod.json")
    except KeyError:
        return None
    return json.loads(raw.decode("utf-8-sig", errors="replace"), strict=False)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Audit a Fabric mods/ directory for duplicates, conflicts, intermediary symbols, and red flags."
    )
    parser.add_argument("mods_dir", type=Path, help="Path to the mods/ directory")
    parser.add_argument(
        "--intermediary",
        type=Path,
        default=None,
        help="Optional path to Fabric intermediary mappings jar or mapped Minecraft jar",
    )
    args = parser.parse_args()

    if not args.mods_dir.is_dir():
        print(f"ERROR: mods directory not found: {args.mods_dir}", file=sys.stderr)
        return 1

    intermediary_symbols: set[str] | None = None
    if args.intermediary is not None:
        if not args.intermediary.is_file():
            print(f"ERROR: intermediary jar not found: {args.intermediary}", file=sys.stderr)
            return 1
        intermediary_symbols = load_intermediary_symbols(args.intermediary)
        if not intermediary_symbols:
            print(f"WARNING: no intermediary symbols found in {args.intermediary}", file=sys.stderr)

    jars = sorted(args.mods_dir.glob("*.jar"))
    mod_entries: list[dict] = []
    id_to_jars: dict[str, list[str]] = defaultdict(list)
    provided_ids: dict[str, list[tuple[str, str]]] = defaultdict(list)
    issues = 0

    for jar in jars:
        try:
            with zipfile.ZipFile(jar, "r") as zf:
                meta = read_fabric_mod_json(zf)
                if meta is None:
                    continue
                mod_id = str(meta.get("id", "")).strip()
                version = str(meta.get("version", "unknown")).strip()
                if mod_id:
                    id_to_jars[mod_id].append(jar.name)
                    provided_ids[mod_id].append((jar.name, version))
                for provided in meta.get("provides", []) or []:
                    if isinstance(provided, str) and provided.strip():
                        provided_ids[provided.strip()].append((jar.name, version))
                mod_entries.append({"jar": jar.name, "id": mod_id, "version": version, "meta": meta})

                class_names = [m for m in zf.namelist() if m.endswith(".class") and not m.startswith("META-INF/")]
                suspicious = [c for c in class_names if SUSPICIOUS_CLASS_RE.search(c)]
                if suspicious:
                    issues += 1
                    sample = ", ".join(suspicious[:5])
                    extra = f" (+{len(suspicious) - 5} more)" if len(suspicious) > 5 else ""
                    print(f"[SUSPICIOUS] {jar.name} ({mod_id} {version}): {sample}{extra}")

                obfuscated_count = sum(
                    1 for c in class_names if OBFUSCATED_SEGMENT_RE.match(Path(c).stem)
                )
                if class_names and obfuscated_count >= 10 and obfuscated_count / len(class_names) > 0.6:
                    print(
                        f"[WARNING] {jar.name} ({mod_id} {version}): "
                        f"{obfuscated_count}/{len(class_names)} classes have very short names (possible obfuscation)"
                    )

                if intermediary_symbols:
                    missing: set[str] = set()
                    for member in class_names:
                        for entry in extract_class_utf8_strings(zf.read(member)):
                            if "_" not in entry:
                                continue
                            for sym in SYMBOL_RE.findall(entry):
                                if sym not in intermediary_symbols:
                                    missing.add(sym)
                    if missing:
                        issues += 1
                        sample = ", ".join(sorted(missing)[:10])
                        extra = f" (+{len(missing) - 10} more)" if len(missing) > 10 else ""
                        print(f"[INTERMEDIARY] {jar.name} ({mod_id} {version}): {len(missing)} missing: {sample}{extra}")
        except (zipfile.BadZipFile, json.JSONDecodeError) as exc:
            issues += 1
            print(f"[ERROR] {jar.name}: failed to inspect jar ({exc})")

    for mod_id, jar_list in sorted(id_to_jars.items()):
        if len(jar_list) > 1:
            issues += 1
            print(f"[DUPLICATE] mod id '{mod_id}' declared in: {', '.join(jar_list)}")

    for entry in mod_entries:
        meta = entry["meta"]
        for field in ("breaks", "conflicts"):
            rules = meta.get(field)
            if not isinstance(rules, dict):
                continue
            for target_id, constraint in sorted(rules.items()):
                if target_id == entry["id"]:
                    continue
                if target_id in provided_ids:
                    targets = ", ".join(f"{j} ({v})" for j, v in provided_ids[target_id])
                    issues += 1
                    print(
                        f"[{field.upper()}] {entry['jar']} ({entry['id']} {entry['version']}) "
                        f"{field} '{target_id}' ({constraint}) -> installed: {targets}"
                    )

    print(f"Audited {len(jars)} jar(s), {len(mod_entries)} Fabric mod(s), {issues} issue(s) found.")
    return 1 if issues else 0


if __name__ == "__main__":
    sys.exit(main())
