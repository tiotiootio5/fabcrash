#!/usr/bin/env python3
"""Audit a Fabric mods/ directory for duplicates, dependency/conflict constraints,
Minecraft version compatibility, optional intermediary symbols, and basic indicators.

All checks are strictly read-only and never execute inspected JAR files.
"""

from __future__ import annotations

import argparse
import json
import re
import struct
import sys
import zipfile
import zlib
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

SYMBOL_RE = re.compile(r"\b(?:class|method|field)_\d+\b")

# Separate stronger indicators from weak/potentially benign naming patterns.
STRONG_INDICATOR_RE = re.compile(
    r"(tokengrab|stealer|discordwebhook|sessionstealer|passwordstealer)",
    re.IGNORECASE,
)
WEAK_INDICATOR_RE = re.compile(
    r"(featuredserver|addserver|serverlistinjector|webhook)",
    re.IGNORECASE,
)
OBFUSCATED_SEGMENT_RE = re.compile(r"^[a-zA-Z]{1,2}$")
MAX_JAR_ENTRIES = 50_000
MAX_JAR_UNCOMPRESSED_BYTES = 512 * 1024 * 1024
MAX_JAR_ENTRY_BYTES = 128 * 1024 * 1024
MAX_FABRIC_METADATA_BYTES = 4 * 1024 * 1024

SEMVER_RE = re.compile(
    r"^v?(\d+)(?:\.(\d+))?(?:\.(\d+))?(?:-([0-9A-Za-z.\-]+))?(?:\+([0-9A-Za-z.\-]+))?$"
)
COMPARATOR_RE = re.compile(r"^(>=|<=|>|<|=|\^|~)?(.+)$")

CP_FIXED_SIZES = {
    3: 4, 4: 4, 5: 8, 6: 8, 7: 2, 8: 2, 9: 4, 10: 4,
    11: 4, 12: 4, 15: 3, 16: 2, 17: 4, 18: 4, 19: 2, 20: 2,
}

# Virtual/runtime mod IDs provided by Minecraft / Java / Fabric Loader itself.
BUILTIN_IDS = {"minecraft", "java", "fabricloader"}


@dataclass(frozen=True)
class SemanticVersion:
    components: tuple[int, ...]
    prerelease: tuple[str | int, ...] | None = None
    raw: str = ""

    @property
    def major(self) -> int:
        return self.components[0]

    @property
    def minor(self) -> int:
        return self.components[1] if len(self.components) > 1 else 0

    @property
    def patch(self) -> int:
        return self.components[2] if len(self.components) > 2 else 0

    @property
    def is_prerelease(self) -> bool:
        return self.prerelease is not None

    def normalized_components(self, length: int = 3) -> tuple[int, ...]:
        if len(self.components) >= length:
            return self.components
        return self.components + (0,) * (length - len(self.components))


def parse_version(raw: str) -> SemanticVersion | None:
    """Parse a Fabric/SemVer-like version string. Returns None if not parseable."""
    if not isinstance(raw, str):
        return None
    s = raw.strip()
    if not s:
        return None
    # Reject wildcard strings here; handled by constraint parser.
    if any(ch in s for ch in "*xX") and re.fullmatch(r"v?\d+(?:\.(?:\d+|[xX*]))*", s):
        return None
    # Handle extended numeric versions like 1.21.1.0 as well as standard 3-part SemVer.
    build_split = s.split("+", 1)
    core_and_pre = build_split[0]
    if core_and_pre.startswith(("v", "V")):
        core_and_pre = core_and_pre[1:]
    if "-" in core_and_pre:
        core, pre_str = core_and_pre.split("-", 1)
    else:
        core, pre_str = core_and_pre, None

    parts = core.split(".")
    if not parts or not all(p.isdigit() for p in parts):
        return None
    comps = tuple(int(p) for p in parts)

    pre_tuple: tuple[str | int, ...] | None = None
    if pre_str is not None:
        if pre_str == "":
            # Fabric Loader supports empty pre-release (e.g. "1.2-") as the earliest
            # possible pre-release for that component tuple.
            pre_tuple = ()
        else:
            pre_parts: list[str | int] = []
            for token in pre_str.split("."):
                if not token:
                    return None
                pre_parts.append(int(token) if token.isdigit() else token)
            pre_tuple = tuple(pre_parts)

    return SemanticVersion(components=comps, prerelease=pre_tuple, raw=s)


def compare_versions(a: SemanticVersion, b: SemanticVersion) -> int:
    """Compare two SemanticVersion instances (-1, 0, 1)."""
    max_len = max(len(a.components), len(b.components), 3)
    ac = a.normalized_components(max_len)
    bc = b.normalized_components(max_len)
    if ac != bc:
        return -1 if ac < bc else 1

    # No prerelease > any prerelease; empty prerelease () is earliest possible.
    if a.prerelease is None and b.prerelease is None:
        return 0
    if a.prerelease is None:
        return 1
    if b.prerelease is None:
        return -1
    if a.prerelease == b.prerelease:
        return 0
    if a.prerelease == ():
        return -1
    if b.prerelease == ():
        return 1

    for ap, bp in zip(a.prerelease, b.prerelease):
        if ap == bp:
            continue
        if isinstance(ap, int) and isinstance(bp, int):
            return -1 if ap < bp else 1
        if isinstance(ap, int):
            # Numeric identifiers have lower precedence than non-numeric.
            return -1
        if isinstance(bp, int):
            return 1
        return -1 if ap < bp else 1

    return -1 if len(a.prerelease) < len(b.prerelease) else 1


def _eval_wildcard(version: SemanticVersion, pattern: str) -> bool | None:
    """Evaluate Fabric X-range (e.g. 1.x, 1.2.x, 1.2.*): >=prefix- <bumped_prefix-."""
    s = pattern.strip().lstrip("vV")
    if s == "*":
        return True
    parts = s.split(".")
    if not all(p.isdigit() or p in ("*", "x", "X") for p in parts):
        return None
    if not any(p in ("*", "x", "X") for p in parts):
        return None

    prefix: list[int] = []
    saw_wildcard = False
    for part in parts:
        if part in ("*", "x", "X"):
            saw_wildcard = True
        elif saw_wildcard:
            # Numeric segment after wildcard (e.g. 1.x.2) is unsupported/invalid.
            return None
        else:
            prefix.append(int(part))

    if not prefix:
        return True

    lower = SemanticVersion(tuple(prefix), prerelease=())
    bumped = list(prefix)
    bumped[-1] += 1
    upper = SemanticVersion(tuple(bumped), prerelease=())
    return compare_versions(version, lower) >= 0 and compare_versions(version, upper) < 0


def _eval_single_predicate(version: SemanticVersion, token: str) -> bool | None:
    """Evaluate one Fabric version predicate token. Returns None if unknown syntax."""
    tok = token.strip()
    if not tok:
        return None
    if tok == "*":
        return True

    m = COMPARATOR_RE.match(tok)
    if not m:
        return None
    op, rhs = m.group(1) or "=", m.group(2).strip()
    if not rhs:
        return None

    # Wildcard (only valid with '=' or no operator, and only in core version before '-' or '+').
    core_rhs = rhs.split("+", 1)[0].split("-", 1)[0]
    if any(ch in core_rhs for ch in ("*", "x", "X")):
        if op != "=":
            return None
        return _eval_wildcard(version, rhs)

    target = parse_version(rhs)
    if target is None:
        return None

    cmp_val = compare_versions(version, target)
    if op == "=":
        return cmp_val == 0
    if op == ">":
        return cmp_val > 0
    if op == ">=":
        return cmp_val >= 0
    if op == "<":
        return cmp_val < 0
    if op == "<=":
        return cmp_val <= 0
    if op == "~":
        # Official Fabric Loader spec:
        # ~a.b.c -> >=a.b.c <a.(b+1).0-
        # ~a.b   -> >=a.b.0 <a.(b+1).0-
        # ~a     -> >=a.0.0 <(a+1).0.0-
        if cmp_val < 0:
            return False
        if len(target.components) == 1:
            upper = SemanticVersion((target.major + 1, 0, 0), prerelease=())
        else:
            upper = SemanticVersion((target.major, target.minor + 1, 0), prerelease=())
        return compare_versions(version, upper) < 0
    if op == "^":
        # Official Fabric Loader spec:
        # ^a.b.c -> >=a.b.c <(a+1).0.0- (no special casing for 0.x).
        if cmp_val < 0:
            return False
        upper = SemanticVersion((target.major + 1, 0, 0), prerelease=())
        return compare_versions(version, upper) < 0
    return None


def match_constraint(version_str: str, constraint: object) -> bool | None:
    """Evaluate a Fabric version constraint (string or list of strings).

    Returns:
      True  -> definitely matches
      False -> definitely does not match
      None  -> unknown (unparseable version or unsupported constraint syntax)
    """
    if isinstance(constraint, list):
        if not constraint:
            return None
        saw_unknown = False
        for item in constraint:
            res = match_constraint(version_str, item)
            if res is True:
                return True
            if res is None:
                saw_unknown = True
        return None if saw_unknown else False

    if not isinstance(constraint, str):
        return None

    expr = constraint.strip()
    if not expr:
        return None
    if expr == "*":
        return True

    ver = parse_version(version_str)
    if ver is None:
        # Exact case-sensitive string fallback for non-SemVer custom versions.
        cleaned_expr = expr[1:].strip() if expr.startswith("=") else expr
        if cleaned_expr == version_str.strip():
            return True
        return None

    # Space-separated predicates in a single string are logical AND.
    # Fabric Loader 0.12+ does not allow whitespace between an operator and its version
    # (see FabricMC/fabric-loader#616), so standalone operator tokens evaluate to UNKNOWN.
    tokens = [t for t in expr.split() if t]
    if not tokens:
        return None

    results = [_eval_single_predicate(ver, tok) for tok in tokens]
    if any(res is None for res in results):
        return None
    return all(res is True for res in results)


def extract_class_utf8_strings(data: bytes) -> list[str]:
    """Safely extract UTF-8 entries from a JVM .class constant pool."""
    if len(data) < 10 or data[:4] != b"\xca\xfe\xba\xbe":
        return []
    cp_count = struct.unpack(">H", data[8:10])[0]
    if cp_count == 0:
        return []
    pos = 10
    strings: list[str] = []
    idx = 1
    while idx < cp_count and pos < len(data):
        tag = data[pos]
        pos += 1
        if tag == 1:  # CONSTANT_Utf8
            if pos + 2 > len(data):
                break
            length = struct.unpack(">H", data[pos:pos + 2])[0]
            pos += 2
            if pos + length > len(data):
                break
            strings.append(data[pos:pos + length].decode("utf-8", errors="ignore"))
            pos += length
        elif tag in CP_FIXED_SIZES:
            step = CP_FIXED_SIZES[tag]
            if pos + step > len(data):
                break
            pos += step
            if tag in (5, 6):  # Long and Double occupy two constant-pool slots.
                idx += 1
        else:
            # Unknown or unsupported constant pool tag; stop cleanly.
            break
        idx += 1
    return strings


def load_intermediary_symbols(jar_path: Path) -> set[str]:
    """Load intermediary class_/method_/field_ symbols from a mappings or mapped MC jar."""
    symbols: set[str] = set()
    with zipfile.ZipFile(jar_path, "r") as zf:
        resource_error = _validate_zip_resource_limits(zf)
        if resource_error:
            raise ValueError(resource_error)
        for name in zf.namelist():
            if name.endswith(".tiny"):
                symbols.update(SYMBOL_RE.findall(zf.read(name).decode("utf-8", errors="ignore")))
            elif name.endswith(".class"):
                symbols.update(SYMBOL_RE.findall(name))
                for entry in extract_class_utf8_strings(zf.read(name)):
                    if "_" in entry:
                        symbols.update(SYMBOL_RE.findall(entry))
    return symbols


def _validate_zip_resource_limits(zf: zipfile.ZipFile) -> str | None:
    infos = zf.infolist()
    if len(infos) > MAX_JAR_ENTRIES:
        return f"archive has too many entries ({len(infos)} > {MAX_JAR_ENTRIES})"
    total = sum(max(0, info.file_size) for info in infos)
    if total > MAX_JAR_UNCOMPRESSED_BYTES:
        return f"archive uncompressed size is too large ({total} bytes)"
    for info in infos:
        if info.file_size > MAX_JAR_ENTRY_BYTES:
            return f"archive member exceeds size limit: {info.filename!r}"
    return None


def _read_zip_member_limited(
    zf: zipfile.ZipFile,
    info: zipfile.ZipInfo,
    max_bytes: int,
    label: str | None = None,
) -> bytes:
    """Read a zip member while enforcing max_bytes against actual decompressed bytes."""
    name = label or info.filename
    if info.file_size > max_bytes:
        raise ValueError(f"{name} exceeds size limit (> {max_bytes} bytes)")
    with zf.open(info, "r") as fh:
        data = fh.read(max_bytes + 1)
    if len(data) > max_bytes:
        raise ValueError(f"{name} exceeds size limit (> {max_bytes} bytes)")
    return data


def read_fabric_mod_json(zf: zipfile.ZipFile) -> dict | None:
    try:
        info = zf.getinfo("fabric.mod.json")
    except KeyError:
        return None
    raw = _read_zip_member_limited(zf, info, MAX_FABRIC_METADATA_BYTES, "fabric.mod.json")
    data = json.loads(raw.decode("utf-8-sig", errors="replace"), strict=False)
    if not isinstance(data, dict):
        raise ValueError("fabric.mod.json top-level value must be a JSON object")
    return data


def _collect_nested_mod_ids(
    zf: zipfile.ZipFile,
    max_depth: int = 4,
    _depth: int = 0,
    _prefix: str = "",
    _budget: list[int] | None = None,
) -> dict[str, list[tuple[str, str]]]:
    """Recursively read metadata of bundled JiJ jars under META-INF/jars/ without extracting."""
    import io

    nested: dict[str, list[tuple[str, str]]] = defaultdict(list)
    if _depth >= max_depth:
        return nested
    if _budget is None:
        _budget = [MAX_JAR_UNCOMPRESSED_BYTES]

    for member in zf.namelist():
        if not (member.startswith("META-INF/jars/") and member.endswith(".jar")):
            continue
        if _budget[0] <= 0:
            break
        label = f"{_prefix}!/{member}" if _prefix else member
        try:
            member_info = zf.getinfo(member)
            entry_limit = min(MAX_JAR_ENTRY_BYTES, _budget[0])
            jar_bytes = _read_zip_member_limited(zf, member_info, entry_limit, label)
            _budget[0] -= len(jar_bytes)
            with zipfile.ZipFile(io.BytesIO(jar_bytes), "r") as nzf:
                resource_error = _validate_zip_resource_limits(nzf)
                if resource_error:
                    continue
                meta = read_fabric_mod_json(nzf)
                if meta:
                    nid = str(meta.get("id", "")).strip()
                    nver = str(meta.get("version", "")).strip()
                    if nid:
                        nested[nid].append((label, nver))
                    for prov in meta.get("provides", []) or []:
                        if isinstance(prov, str) and prov.strip():
                            nested[prov.strip()].append((label, nver))
                deeper = _collect_nested_mod_ids(
                    nzf,
                    max_depth=max_depth,
                    _depth=_depth + 1,
                    _prefix=label,
                    _budget=_budget,
                )
                for d_id, d_entries in deeper.items():
                    nested[d_id].extend(d_entries)
        except (zipfile.BadZipFile, zlib.error, RuntimeError, json.JSONDecodeError, ValueError, KeyError):
            continue
    return nested


def _format_constraint(constraint: object) -> str:
    if isinstance(constraint, list):
        return " | ".join(str(x) for x in constraint)
    return str(constraint)


def audit_mods_dir(
    mods_dir: Path,
    mc_version: str | None = None,
    intermediary_path: Path | None = None,
    java_version: str | None = None,
    loader_version: str | None = None,
) -> tuple[int, int, int, list[str]]:
    """Run read-only audit on mods_dir.

    Returns (errors, warnings, mod_count, messages).
    """
    messages: list[str] = []
    errors = 0
    warnings = 0

    intermediary_symbols: set[str] | None = None
    if intermediary_path is not None:
        try:
            intermediary_symbols = load_intermediary_symbols(intermediary_path)
        except (zipfile.BadZipFile, zlib.error, RuntimeError, OSError) as exc:
            intermediary_symbols = None
            warnings += 1
            messages.append(
                f"[INTERMEDIARY_UNKNOWN] Cannot read intermediary jar {intermediary_path} ({exc}); "
                "cross-version heuristic skipped (result is UNKNOWN)."
            )
        else:
            if not intermediary_symbols:
                intermediary_symbols = None
                warnings += 1
                messages.append(
                    f"[INTERMEDIARY_UNKNOWN] No intermediary symbols extracted from {intermediary_path}; "
                    "unknown mapping format or empty jar (result is UNKNOWN)."
                )

    jars = sorted(mods_dir.glob("*.jar"))
    mod_entries: list[dict] = []
    id_to_jars: dict[str, list[tuple[str, str]]] = defaultdict(list)
    provided_ids: dict[str, list[tuple[str, str, bool]]] = defaultdict(list)
    # tuple: (jar_name, version, is_nested)

    for jar in jars:
        try:
            with zipfile.ZipFile(jar, "r") as zf:
                resource_error = _validate_zip_resource_limits(zf)
                if resource_error:
                    errors += 1
                    messages.append(f"[ERROR] {jar.name}: archive rejected ({resource_error})")
                    continue
                meta = read_fabric_mod_json(zf)
                if meta is None:
                    messages.append(f"[INFO] {jar.name}: no fabric.mod.json (not a Fabric mod or library jar)")
                    continue
                mod_id = str(meta.get("id", "")).strip()
                version = str(meta.get("version", "")).strip()
                if not mod_id:
                    errors += 1
                    messages.append(f"[ERROR] {jar.name}: fabric.mod.json is missing required 'id' field")
                    continue
                if not version:
                    warnings += 1
                    messages.append(f"[WARNING] {jar.name} ({mod_id}): fabric.mod.json is missing 'version' field")
                    version = "unknown"

                id_to_jars[mod_id].append((jar.name, version))
                provided_ids[mod_id].append((jar.name, version, False))

                provides_raw = meta.get("provides", [])
                if isinstance(provides_raw, list):
                    for provided in provides_raw:
                        if isinstance(provided, str) and provided.strip():
                            provided_ids[provided.strip()].append((jar.name, version, False))

                for nid, nlist in _collect_nested_mod_ids(zf).items():
                    for nname, nver in nlist:
                        provided_ids[nid].append((f"{jar.name}!/{nname}", nver or "unknown", True))

                mod_entries.append({"jar": jar.name, "id": mod_id, "version": version, "meta": meta})

                class_names = [
                    m for m in zf.namelist()
                    if m.endswith(".class") and not m.startswith("META-INF/")
                ]

                strong_hits = [c for c in class_names if STRONG_INDICATOR_RE.search(c)]
                weak_hits = [
                    c for c in class_names
                    if not STRONG_INDICATOR_RE.search(c) and WEAK_INDICATOR_RE.search(c)
                ]
                if strong_hits:
                    warnings += 1
                    sample = ", ".join(strong_hits[:5])
                    extra = f" (+{len(strong_hits) - 5} more)" if len(strong_hits) > 5 else ""
                    messages.append(
                        f"[INDICATOR:HIGH] {jar.name} ({mod_id} {version}): unusual class name(s) "
                        f"(manual review suggested; NOT proof of malware): {sample}{extra}"
                    )
                if weak_hits:
                    warnings += 1
                    sample = ", ".join(weak_hits[:5])
                    extra = f" (+{len(weak_hits) - 5} more)" if len(weak_hits) > 5 else ""
                    messages.append(
                        f"[INDICATOR:LOW] {jar.name} ({mod_id} {version}): name pattern may be benign "
                        f"(verify context before flagging): {sample}{extra}"
                    )

                obfuscated_count = sum(
                    1 for c in class_names if OBFUSCATED_SEGMENT_RE.match(Path(c).stem)
                )
                if class_names and obfuscated_count >= 10 and obfuscated_count / len(class_names) > 0.6:
                    messages.append(
                        f"[INFO] {jar.name} ({mod_id} {version}): "
                        f"{obfuscated_count}/{len(class_names)} classes have 1-2 char names "
                        "(may be obfuscated or minimized; not proof of malware)"
                    )

                if intermediary_symbols:
                    missing: set[str] = set()
                    for member in class_names:
                        member_info = zf.getinfo(member)
                        try:
                            class_bytes = _read_zip_member_limited(zf, member_info, MAX_JAR_ENTRY_BYTES, member)
                        except ValueError:
                            continue
                        for entry in extract_class_utf8_strings(class_bytes):
                            if "_" not in entry:
                                continue
                            for sym in SYMBOL_RE.findall(entry):
                                if sym not in intermediary_symbols:
                                    missing.add(sym)
                    if missing:
                        warnings += 1
                        sample = ", ".join(sorted(missing)[:10])
                        extra = f" (+{len(missing) - 10} more)" if len(missing) > 10 else ""
                        messages.append(
                            f"[INTERMEDIARY] {jar.name} ({mod_id} {version}): "
                            f"{len(missing)} symbol(s) not found in provided mappings "
                            "(heuristic only — does not prove incompatibility or malware): "
                            f"{sample}{extra}"
                        )
        except (zipfile.BadZipFile, zlib.error, RuntimeError, json.JSONDecodeError, ValueError, OSError) as exc:
            errors += 1
            messages.append(f"[ERROR] {jar.name}: corrupted/unreadable jar or invalid fabric.mod.json ({exc})")

    # 1. Duplicate top-level mod IDs / multiple versions of the same mod.
    for mod_id, jar_list in sorted(id_to_jars.items()):
        if len(jar_list) > 1:
            errors += 1
            details = ", ".join(f"{j} ({v})" for j, v in jar_list)
            messages.append(f"[DUPLICATE] mod id '{mod_id}' declared in multiple jars: {details}")

    runtime_targets: dict[str, tuple[str | None, str, str]] = {
        "minecraft": (mc_version, "MC_INCOMPATIBLE", "MC_UNKNOWN"),
        "java": (java_version, "JAVA_INCOMPATIBLE", "JAVA_UNKNOWN"),
        "fabricloader": (loader_version, "LOADER_INCOMPATIBLE", "LOADER_UNKNOWN"),
    }

    # 2. Runtime (MC/Java/Loader) compatibility, depends, recommends/suggests, breaks, conflicts.
    for entry in mod_entries:
        meta = entry["meta"]
        mod_label = f"{entry['jar']} ({entry['id']} {entry['version']})"

        depends = meta.get("depends")
        if isinstance(depends, dict):
            for rt_id, (rt_ver, err_tag, unk_tag) in runtime_targets.items():
                if rt_ver is not None and rt_id in depends:
                    rt_constraint = depends[rt_id]
                    res = match_constraint(rt_ver, rt_constraint)
                    if res is False:
                        errors += 1
                        messages.append(
                            f"[{err_tag}] {mod_label} requires {rt_id} "
                            f"'{_format_constraint(rt_constraint)}', target is '{rt_ver}'"
                        )
                    elif res is None:
                        warnings += 1
                        messages.append(
                            f"[{unk_tag}] {mod_label} has unrecognized {rt_id} constraint "
                            f"'{_format_constraint(rt_constraint)}' for target '{rt_ver}'"
                        )

            for dep_id, constraint in sorted(depends.items()):
                if dep_id in BUILTIN_IDS:
                    continue
                if dep_id not in provided_ids:
                    errors += 1
                    messages.append(
                        f"[MISSING_DEP] {mod_label} depends on '{dep_id}' "
                        f"({_format_constraint(constraint)}), not found in mods/ or nested jars"
                    )
                else:
                    matches = [
                        (j, v, match_constraint(v, constraint))
                        for j, v, _ in provided_ids[dep_id]
                    ]
                    if not any(m[2] is True for m in matches):
                        if any(m[2] is None for m in matches):
                            warnings += 1
                            inst = ", ".join(f"{j} ({v})" for j, v, _ in matches)
                            messages.append(
                                f"[DEP_UNKNOWN] {mod_label} depends on '{dep_id}' "
                                f"({_format_constraint(constraint)}); cannot verify installed: {inst}"
                            )
                        else:
                            errors += 1
                            inst = ", ".join(f"{j} ({v})" for j, v, _ in matches)
                            messages.append(
                                f"[DEP_MISMATCH] {mod_label} depends on '{dep_id}' "
                                f"({_format_constraint(constraint)}), installed: {inst}"
                            )

        for opt_field in ("recommends", "suggests"):
            opt_map = meta.get(opt_field)
            if not isinstance(opt_map, dict):
                continue
            for dep_id, constraint in sorted(opt_map.items()):
                if dep_id in BUILTIN_IDS:
                    continue
                if dep_id not in provided_ids:
                    messages.append(
                        f"[INFO] {mod_label} {opt_field} optional '{dep_id}' "
                        f"({_format_constraint(constraint)})"
                    )

        for field in ("breaks", "conflicts"):
            rules = meta.get(field)
            if not isinstance(rules, dict):
                continue
            for target_id, constraint in sorted(rules.items()):
                if target_id == entry["id"]:
                    continue
                if target_id in runtime_targets:
                    rt_ver = runtime_targets[target_id][0]
                    if rt_ver is not None:
                        res = match_constraint(rt_ver, constraint)
                        if res is True:
                            if field == "breaks":
                                errors += 1
                            else:
                                warnings += 1
                            messages.append(
                                f"[{field.upper()}] {mod_label} {field} {target_id} "
                                f"({_format_constraint(constraint)}) -> target is '{rt_ver}'"
                            )
                        elif res is None:
                            warnings += 1
                            messages.append(
                                f"[{field.upper()}_UNKNOWN] {mod_label} declares {field} '{target_id}' "
                                f"({_format_constraint(constraint)}); cannot verify target '{rt_ver}'"
                            )
                    continue
                if target_id not in provided_ids:
                    continue
                for target_jar, target_ver, _ in provided_ids[target_id]:
                    res = match_constraint(target_ver, constraint)
                    if res is True:
                        if field == "breaks":
                            errors += 1
                            messages.append(
                                f"[BREAKS] {mod_label} breaks '{target_id}' "
                                f"({_format_constraint(constraint)}) -> matched {target_jar} ({target_ver})"
                            )
                        else:
                            warnings += 1
                            messages.append(
                                f"[CONFLICTS] {mod_label} conflicts with '{target_id}' "
                                f"({_format_constraint(constraint)}) -> matched {target_jar} ({target_ver})"
                            )
                    elif res is None:
                        warnings += 1
                        messages.append(
                            f"[{field.upper()}_UNKNOWN] {mod_label} declares {field} '{target_id}' "
                            f"({_format_constraint(constraint)}); cannot verify {target_jar} ({target_ver})"
                        )

    return errors, warnings, len(mod_entries), messages


def _configure_stdio() -> None:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(errors="replace")
            except (OSError, ValueError):
                pass


ERROR_TAGS = (
    "[ERROR]",
    "[DUPLICATE]",
    "[MC_INCOMPATIBLE]",
    "[JAVA_INCOMPATIBLE]",
    "[LOADER_INCOMPATIBLE]",
    "[MISSING_DEP]",
    "[DEP_MISMATCH]",
    "[BREAKS]",
)


def main(argv: Iterable[str] | None = None) -> int:
    _configure_stdio()
    parser = argparse.ArgumentParser(
        description=(
            "Audit a Fabric mods/ directory for duplicates, dependency/conflict constraints, "
            "Minecraft/Java/Loader compatibility, optional intermediary symbols, and basic indicators."
        )
    )
    parser.add_argument("mods_dir", type=Path, help="Path to the mods/ directory")
    parser.add_argument(
        "--mc-version",
        type=str,
        default=None,
        help="Target Minecraft version to check against depends.minecraft (e.g. 1.21.1)",
    )
    parser.add_argument(
        "--java-version",
        type=str,
        default=None,
        help="Target Java version to check against depends/breaks java (e.g. 21 or 21.0.4)",
    )
    parser.add_argument(
        "--loader-version",
        type=str,
        default=None,
        help="Target Fabric Loader version to check against depends/breaks fabricloader (e.g. 0.16.10)",
    )
    parser.add_argument(
        "--intermediary",
        type=Path,
        default=None,
        help="Optional path to Fabric intermediary mappings jar or mapped Minecraft jar",
    )
    parser.add_argument(
        "--strict",
        action="store_true",
        help="Return non-zero exit code on warnings as well as errors",
    )
    parser.add_argument(
        "--errors-only",
        action="store_true",
        help="Show only error messages (omit warnings, indicators, and info lines)",
    )
    parser.add_argument(
        "--max-items",
        type=int,
        default=30,
        help="Max messages to emit (default: 30, 0=unlimited)",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Emit compact machine-readable JSON output",
    )
    args = parser.parse_args(list(argv) if argv is not None else None)

    if not args.mods_dir.is_dir():
        print(f"ERROR: mods directory not found: {args.mods_dir}", file=sys.stderr)
        return 1

    if args.intermediary is not None and not args.intermediary.is_file():
        print(f"ERROR: intermediary jar not found: {args.intermediary}", file=sys.stderr)
        return 1

    errors, warnings, mod_count, messages = audit_mods_dir(
        args.mods_dir,
        mc_version=args.mc_version,
        intermediary_path=args.intermediary,
        java_version=args.java_version,
        loader_version=args.loader_version,
    )
    jar_count = len(list(args.mods_dir.glob("*.jar")))
    filtered = [
        m for m in messages
        if not args.errors_only or m.startswith(ERROR_TAGS)
    ]
    shown = filtered[: args.max_items] if args.max_items > 0 else filtered
    omitted = len(filtered) - len(shown)

    if args.json:
        payload: dict[str, object] = {
            "jars": jar_count,
            "mods": mod_count,
            "errors": errors,
            "warnings": warnings,
            "messages": shown,
        }
        if omitted:
            payload["omitted_messages"] = omitted
        print(json.dumps(payload, separators=(",", ":")))
    else:
        for line in shown:
            print(line)
        if omitted:
            print(f"... (+{omitted} more message(s))")
        print(
            f"Audited {jar_count} jar(s), {mod_count} Fabric mod(s), "
            f"{errors} error(s), {warnings} warning(s)."
        )
    if errors > 0 or (args.strict and warnings > 0):
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
