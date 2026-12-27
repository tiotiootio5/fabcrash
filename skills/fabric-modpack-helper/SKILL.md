---
name: fabric-modpack-helper
description: Diagnose Minecraft Fabric modpack crashes, audit mod conflicts and intermediary compatibility, verify config/lang/mrpack hygiene, and maintain a versioned crash ledger. Use when working with Fabric mods/, config/, options.txt, latest.log, crash-reports/, hs_err_pid*.log, .mrpack, or Packwiz files.
---

# Fabric Modpack Helper

Universal troubleshooting, auditing, and maintenance workflow for Minecraft Fabric modpacks.

## 1. Crash & Conflict Diagnosis

Classify every failure before proposing a fix:

1. **Fabric Dependency / Loader Errors:** Missing required mod, incompatible version range, or declared `breaks`/`conflicts` in `fabric.mod.json` (`Incompatible mods found!`, `ModResolutionException`).
2. **Version / API Mismatch:** `NoClassDefFoundError`, `NoSuchMethodError`, `NoSuchFieldError`, `IncompatibleClassChangeError`, or `AbstractMethodError` — usually caused by a mod built for a different Minecraft, Fabric API, or library version.
3. **Mixin Apply Failures:** `MixinApplyError`, `InvalidInjectionException`, `MixinTransformerError` — identify the exact mixin class, target class, and owning mod ID; check for two mods injecting into the same target or a cross-version jar mismatch.
4. **Native / GPU Crashes (`hs_err_pid*.log`):** JVM SIGSEGV/EXCEPTION_ACCESS_VIOLATION inside native libraries (`libGL`, `libvulkan`, `nvoglv64`, `atio6axx`, `igxelpicd64`, `libglfw`, `libopenal`). Treat as **Hardware-specific** unless reproducible across drivers/GPUs.
5. **Hidden Silent Exits:** Process exits with no crash report or truncated `latest.log` — check for background/threaded input or event-polling mods, native crashes, or OOM kills masking the real Java exception. Inspect JVM exit codes, launcher logs, and recent thread stack traces.

## 2. Mandatory Crash Ledger

Whenever a crash or mod conflict is solved, record an entry in `crashes.md` (create it using [references/crash-ledger-template.md](references/crash-ledger-template.md) if absent) with exact fields:

- `MC Version` (e.g. `1.21.1`)
- `Fabric Loader` (e.g. `0.16.10`)
- `Mod & Version` (exact mod ID + jar version)
- `Scope` (`Universal` vs `Hardware-specific`)
- `Root Cause` (concise technical cause)
- `Fix` (exact version change, config edit, or removal)
- `Evidence` (log filename and line number/range)

## 3. Safe Mod Updates

- **Channel priority:** Prefer the latest `release` build over `beta` or `alpha`. Only use `beta`/`alpha` when no stable `release` exists for the target Minecraft version.
- **Stepwise rollback:** When an updated mod breaks the pack, downgrade **one version step at a time** until the regression clears.
- **Pre-flight conflict audit:** Run `scripts/audit_mods.py <mods_dir>` to detect duplicate mod IDs and declared `breaks`/`conflicts` from `fabric.mod.json`.
- **Cross-version jar verification:** When testing a jar built for an adjacent MC version, run `scripts/audit_mods.py <mods_dir> --intermediary <intermediary.jar>` to verify referenced `intermediary` bytecode symbols (`class_*`, `method_*`, `field_*`) exist in the target MC mappings.

## 4. Config & Pack Hygiene

- **Encoding & EOF:** All text configs, JSON, TOML, and Markdown files must be **UTF-8 without BOM** with **zero trailing blank lines at EOF**.
- **JSON / JSON5:** Must parse cleanly. **By default, do NOT minify** — keep configs in normal, readable pretty-printed multi-line formatting. Only run `scripts/minify_json.py` on `.json` files when the **user explicitly requests** minified/single-line output (UTF-8 No-BOM, zero trailing newline). If the user does not specify a preference, always follow this plugin default.
- **TOML:** Keep `.toml` files **multi-line**. Never minify TOML onto a single line.
- **Config verification:** Run `scripts/verify_configs.py <config_dir>` to validate encoding, JSON syntax, EOF cleanliness, and multi-line TOML formatting.
- **Modrinth `.mrpack` validation:** Run `scripts/check_mrpack.py <pack.mrpack>` to verify every `files[]` entry in `modrinth.index.json` has a valid `fileSize`, `hashes.sha1`, and `hashes.sha512`.
- **Language parity:** Run `scripts/verify_lang.py <lang_dir>` to compare all locale JSON files against `en_us.json` and report missing or extra keys.
- **Factual `.mrpack` changelogs:** Diff old vs new `modrinth.index.json` `files[]` paths and versions directly; never guess or invent changes.

## 5. Bundled Scripts & References

All scripts use Python 3 stdlib only (no external packages, no network calls):

- `scripts/audit_mods.py <mods_dir> [--intermediary <jar>]` — duplicate mod IDs, `breaks`/`conflicts`, and optional intermediary symbol audit.
- `scripts/verify_configs.py <path> [...]` — UTF-8 No-BOM, JSON validity, zero trailing blank lines, and multi-line TOML check.
- `scripts/minify_json.py <path> [...] [--check]` — optional; minify `.json` files to single-line UTF-8 No-BOM with zero trailing newline **only when explicitly requested by the user**.
- `scripts/check_mrpack.py <pack.mrpack|modrinth.index.json>` — validate `modrinth.index.json` `files[]` sizes and SHA-1/SHA-512 hashes.
- `scripts/verify_lang.py <lang_dir> [--base en_us.json]` — compare locale JSON keys against `en_us.json`.
- `references/crash-ledger-template.md` — blank `crashes.md` template table.

## 6. Output Style

- Lead with the answer first.
- Be concise and factual; no filler.
- Cite exact filenames, mod versions, and log line numbers.
