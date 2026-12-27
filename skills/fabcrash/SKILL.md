---
name: fabcrash
description: General-purpose Minecraft Fabric modpack workflow for diagnosing crashes and logs, auditing mod conflicts and red flags, planning safe updates/downgrades, checking .mrpack/config hygiene, and logging resolved crashes.
---

# fabcrash

Clean, general-purpose workflow for creating, updating, and troubleshooting **Minecraft Fabric** modpacks.

## 1. Diagnose Crashes & Logs

Run `scripts/parse_log.py <log_file>` first to extract actionable lines from `latest.log`, `launcher_log.txt`, or `crash-reports/*.txt`, then classify the failure:

1. **Fabric Dependency / Loader Errors:** Missing required mod, incompatible version range, or declared `breaks`/`conflicts` (`Incompatible mods found`, `ModResolutionException`).
2. **API / Version Mismatches:** `NoClassDefFoundError`, `NoSuchMethodError`, `NoSuchFieldError`, `IncompatibleClassChangeError`, or `AbstractMethodError`.
3. **Mixin Failures:** `MixinApplyError`, `InvalidInjectionException`, `MixinTransformerError` — identify the mixin class, target class, and owning mod ID.
4. **Native GPU / Driver Crashes (`hs_err_pid*.log`):** JVM `SIGSEGV` or `EXCEPTION_ACCESS_VIOLATION` inside native libraries (`libGL`, `libvulkan`, `nvoglv64`, `atio6axx`, `igxelpicd64`, `libglfw`, `libopenal`).
5. **Silent Exits:** Process exits with no crash report or truncated logs — check for silent exits masked by threaded input/event-polling mods, native crashes, OOM kills, or launcher exit codes.

## 2. Audit Mods & Conflicts

Run `scripts/audit_mods.py <mods_dir> [--mc-version <ver>] [--intermediary <jar>] [--strict]` to inspect `mods/` (read-only; never executes JAR files):

- Duplicate mod IDs across jars
- Declared `breaks`, `conflicts`, `depends`, `provides`, and nested `META-INF/jars/` dependencies evaluated against Fabric version constraints
- Minecraft version compatibility (`depends.minecraft` when `--mc-version` is provided: `COMPATIBLE`, `INCOMPATIBLE`, or `UNKNOWN` — unparseable/unsupported constraints such as whitespace-separated operators like `>= 1.21.0` return `UNKNOWN`, never `COMPATIBLE` or false `INCOMPATIBLE`)
- Optional cross-version bytecode symbol heuristic using `--intermediary <path-to-jar>` (reported as `[INTERMEDIARY]` warning or `[INTERMEDIARY_UNKNOWN]` when unreadable/unknown; never proof of incompatibility or malware)
- Lightweight class-name indicators (`[INDICATOR:HIGH]` / `[INDICATOR:LOW]`; never treated as confirmed malware)

## 3. Safe Updates & Downgrades

- **Channel priority:** Prefer the latest stable `release` over `beta`/`alpha`. Only use `beta`/`alpha` when no stable release exists for that Minecraft version.
- **Fix order:**
  1. De-conflict configuration first
  2. Downgrade **one version step at a time**
  3. Replace or remove the offending mod

## 4. Normal Pack & Config Hygiene

- Keep JSON, JSON5, and TOML files valid, UTF-8, and human-readable (do **not** minify configs or strip trailing newlines).
- Run `scripts/audit_configs.py <config_dir>` to validate `.json`, `.toml` (stdlib `tomllib` on Python 3.11+), and `options.txt` (`key:value` syntax & duplicate keys), plus encoding/BOM and empty/corrupted files. Unsupported formats (`.json5`, `.cfg`, `.yaml`, etc.) are reported as `[UNSUPPORTED]`, not invalid.
- Run `scripts/check_mrpack.py <pack.mrpack>` to validate MRPACK v1 structure (`formatVersion`, `game`, safe relative paths, zip CRC integrity, duplicate paths, `fileSize`, `hashes.sha1`, `hashes.sha512`, download URLs, and optional `env`).

## 5. Crash Ledger (`crashes.md`)

Whenever a crash or conflict is resolved, record an entry using the exact columns from [references/crash-ledger-template.md](references/crash-ledger-template.md):

- `MC Version`
- `Fabric Loader`
- `Mod & Version`
- `Scope` (`Universal` vs `Hardware`)
- `Root Cause`
- `Fix`
- `Evidence` (log filename and line number)

**Behavior by environment (same format everywhere):**

- **Coding agents with file access** (`Claude Code`, `Antigravity`, `Codex` CLI/IDE): update `crashes.md` in the project directory on disk (create it from [references/crash-ledger-template.md](references/crash-ledger-template.md) only if requested or already in use). Check for an existing row with the same `MC Version`, `Mod & Version`, and `Root Cause` before appending to avoid duplicates.
- **Chat-only environments** (`Claude.ai` / Claude Chat without local file write access): do **not** try to create or write local files. Keep the resolved crash entry in **conversation/memory** using the same `references/crash-ledger-template.md` table format, and output the ready-to-copy Markdown row in chat so the user can save it themselves.

## Output Style

- Lead with the answer first.
- Be concise and factual.
- Cite exact file names, mod versions, and error lines.

## Bundled Scripts

All scripts use Python 3 stdlib only (no external packages, no network calls) and support `--json` for machine-readable output:

- `scripts/audit_mods.py <mods_dir> [--mc-version <ver>] [--intermediary <jar>] [--strict] [--json]` — duplicate IDs, Fabric version constraints (`depends`/`breaks`/`conflicts`/`provides`), nested JiJ deps, MC version check, optional intermediary heuristic, and lightweight indicators.
- `scripts/audit_configs.py <path> [...] [--strict] [--quiet-unsupported] [--json]` — read-only JSON/TOML/`options.txt`/encoding validator with explicit unsupported-format reporting.
- `scripts/check_mrpack.py <pack.mrpack|modrinth.index.json> [--strict] [--json]` — validate MRPACK v1 spec, safe archive paths, CRC integrity, and `files[]` sizes/hashes/URLs.
- `scripts/parse_log.py <log_file> [--tail N] [--max-hits N] [--context N] [--json]` — stream-parse logs with exact line numbers, deduplication, exception chains, and structured assessment.
