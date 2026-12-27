#!/usr/bin/env python3
"""Audit Fabric mod jars for duplicate IDs, breaks/conflicts, and intermediary symbols."""

import argparse
import json
import re
import struct
import sys
import zipfile
from collections import defaultdict
from pathlib import Path

SYMBOL_RE = re.compile(r"\b(?:class|method|field)_\d+\b")

# JVM constant pool tag -> fixed payload byte size (excluding 1-byte tag)
CP_FIXED_SIZES = {
    3: 4,   # Integer
    4: 4,   # Float
    5: 8,   # Long (consumes 2 slots)
    6: 8,   # Double (consumes 2 slots)
    7: 2,   # Class
    8: 2,   # String
    9: 4,   # Fieldref
    10: 4,  # Methodref
    11: 4,  # InterfaceMethodref
    12: 4,  # NameAndType
    15: 3,  # MethodHandle
    16: 2,  # MethodType
    17: 4,  # Dynamic
    18: 4,  # InvokeDynamic
    19: 2,  # Module
    20: 2,  # Package
}


def extract_class_utf8_strings(data: bytes) -> list[str]:
    """Parse UTF-8 entries from a JVM .class constant pool."""
    if len(data) < 10 or data[:4] != b"\xca\xfe\xba\xbe":
        return []
    cp_count = struct.unpack(">H", data[8:10])[0]
    pos = 10
    strings: list[str] = []
    idx = 1
    while idx < cp_count and pos < len(data):
        tag = data[pos]
        pos += 1
        if tag == 1:  # Utf8
            if pos + 2 > len(data):
                break
            length = struct.unpack(">H", data[pos:pos + 2])[0]
            pos += 2
            raw = data[pos:pos + length]
            pos += length
            strings.append(raw.decode("utf-8", errors="ignore"))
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
            if name.endswith(".tiny") or name == "mappings/mappings.tiny":
                text = zf.read(name).decode("utf-8", errors="ignore")
                symbols.update(SYMBOL_RE.findall(text))
            elif name.endswith(".class"):
                symbols.update(SYMBOL_RE.findall(name))
                for entry in extract_class_utf8_strings(zf.read(name)):
                    if "_" in entry:
                        symbols.update(SYMBOL_RE.findall(entry))
    return symbols


def read_fabric_mod_json(zf: zipfile.ZipFile) -> dict | None:
    """Read fabric.mod.json from a jar if present."""
    try:
        raw = zf.read("fabric.mod.json")
    except KeyError:
        return None
    text = raw.decode("utf-8-sig", errors="replace")
    return json.loads(text, strict=False)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Audit a Fabric mods directory for duplicates, conflicts, and intermediary mismatches."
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
            print(f"WARNING: no intermediary symbols extracted from {args.intermediary}", file=sys.stderr)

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

                if intermediary_symbols:
                    missing: set[str] = set()
                    for member in zf.namelist():
                        if not member.endswith(".class"):
                            continue
                        for s in extract_class_utf8_strings(zf.read(member)):
                            if "_" not in s:
                                continue
                            for sym in SYMBOL_RE.findall(s):
                                if sym not in intermediary_symbols:
                                    missing.add(sym)
                    if missing:
                        issues += 1
                        sample = ", ".join(sorted(missing)[:10])
                        extra = f" (+{len(missing) - 10} more)" if len(missing) > 10 else ""
                        print(f"[INTERMEDIARY] {jar.name} ({mod_id} {version}): {len(missing)} missing symbols: {sample}{extra}")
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
