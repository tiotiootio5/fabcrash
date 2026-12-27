---
name: fabric-modpack-helper
description: Diagnose Minecraft Fabric modpack crashes, audit mod conflicts and intermediary compatibility, validate configs and .mrpack archives, and maintain an optional versioned crash ledger. Use when working with Fabric mods/, config/, options.txt, latest.log, crash-reports/, hs_err_pid*.log, .mrpack, or Packwiz files.
---

# Fabric Modpack Helper

Universal troubleshooting, auditing, and maintenance workflow for Minecraft Fabric modpacks.

## 1. Crash & Conflict Diagnosis

Run `scripts/diagnose.py <log_or_dir>` when logs are available, then classify every failure before proposing a fix:

1. **Fabric Dependency / Loader Errors:** Missing required mod, incompatible version range, or declared `breaks`/`conflicts` in `fabric.mod.json` (`Incompatible mods found!`, `ModResolutionException`).
2. **Version / API Mismatch:** `NoClassDefFoundError`, `NoSuchMethodError`, `NoSuchFieldError`, `IncompatibleClassChangeError`, or `AbstractMethodError` — usually caused by a mod built for a different Minecraft, Fabric API, or library version.
3. **Mixin Apply Failures:** `MixinApplyError`, `InvalidInjectionException`, `MixinTransformerError` — identify the exact mixin class, target class, and owning mod ID; check for two mods injecting into the same target or a cross-version jar mismatch.
4. **Native / GPU Crashes (`hs_err_pid*.log`):** JVM `SIGSEGV` or `EXCEPTION_ACCESS_VIOLATION` inside native libraries (`libGL`, `libvulkan`, `nvoglv64`, `atio6axx`, `igxelpicd64`, `libglfw`, `libopenal`). Treat as **Hardware-specific** unless reproducible across drivers/GPUs.
5. **Silent / Truncated Exits:** Process exits with no crash report or truncated `latest.log` — check JVM exit codes, launcher logs, OOM kills, native crashes, or background threads that may mask the real Java exception.

After local classification, **follow a Plan → Research → Permission flow** before changing any files:

- **Plan:** Write a short investigation plan listing suspected mod(s), exact error signature, and MC/Fabric Loader versions.
- **Research (`search-fabric`):** Use `skills/search-fabric/SKILL.md` (web search/fetch) to gather all relevant upstream context — GitHub Issues/PRs, Modrinth/CurseForge pages, changelogs, and known safe versions.
- **Safe files & user permission:** Only suggest verified, official sources (Modrinth, CurseForge, or official GitHub Releases). **Ask the user for permission first** before downloading, replacing, removing, or editing any mod jar or config file.

## 2. Optional Crash Ledger

If `crashes.md` already exists in the project or the user explicitly asks to log resolved issues, record an entry using [references/crash-ledger-template.md](references/crash-ledger-template.md) with:

- `MC Version` (e.g. `1.21.1`)
- `Fabric Loader` (e.g. `0.16.10`)
- `Mod & Version` (exact mod ID + jar version)
- `Scope` (`Universal` vs `Hardware-specific`)
- `Root Cause` (concise technical cause)
- `Fix` (exact version change, config edit, or removal)
- `Evidence` (log filename and line number/range)

Do not create `crashes.md` automatically unless requested.

## 3. Safe Mod Updates

- **Channel priority:** Prefer the latest `release` build over `beta` or `alpha`. Only use `beta`/`alpha` when no stable `release` exists for the target Minecraft version.
- **Stepwise rollback:** When an updated mod breaks the pack, downgrade **one version step at a time** until the regression clears.
- **Conflict audit:** Run `scripts/mods.py <mods_dir>` to detect duplicate mod IDs and declared `breaks`/`conflicts` from `fabric.mod.json`.
- **Cross-version jar verification:** When testing a jar built for an adjacent MC version, run `scripts/mods.py <mods_dir> --intermediary <intermediary.jar>` to verify referenced `intermediary` bytecode symbols (`class_*`, `method_*`, `field_*`) exist in the target MC mappings.

## 4. Config & Pack Hygiene

- **Encoding:** Save text configs, JSON, TOML, and Markdown files as **UTF-8 without BOM**.
- **Readable formatting by default:** Keep JSON, JSON5, and TOML in normal, readable multi-line formatting. Only use compact/single-line JSON when the **user explicitly requests** it; otherwise follow this plugin default.
- **TOML:** Keep `.toml` files **multi-line** and syntactically valid.
- **Config tool:** Run `scripts/config.py check <config_dir>` to validate UTF-8 No-BOM encoding, JSON syntax, and multi-line TOML. Use `scripts/config.py format <path>` for pretty-printed JSON, or `scripts/config.py compact <path>` only when explicitly requested.
- **Modrinth `.mrpack` validation:** Run `scripts/mrpack.py <pack.mrpack>` to verify every `files[]` entry in `modrinth.index.json` has valid `fileSize`, `hashes.sha1`, and `hashes.sha512`.
- **Factual `.mrpack` changelogs:** Diff old vs new `modrinth.index.json` `files[]` paths and versions directly; never guess or invent changes.

## 5. Bundled Scripts & References

All scripts use Python 3 stdlib only (no external packages, no network calls):

- `scripts/diagnose.py <path> [...] [--max-hits N]` — classify `latest.log`, `crash-reports/`, and `hs_err_pid*.log`.
- `scripts/mods.py <mods_dir> [--intermediary <jar>]` — duplicate mod IDs, `breaks`/`conflicts`, and optional intermediary symbol audit.
- `scripts/config.py check|format|compact <path> [...]` — validate configs (UTF-8 No-BOM, JSON, multi-line TOML), pretty-print JSON, or compact JSON only when explicitly requested.
- `scripts/mrpack.py <pack.mrpack|modrinth.index.json>` — validate `modrinth.index.json` `files[]` sizes and SHA-1/SHA-512 hashes.
- `references/crash-ledger-template.md` — optional blank `crashes.md` template table.

## 6. Output Style

- Lead with the answer first.
- Be concise and factual; no filler.
- Cite exact filenames, mod versions, and log line numbers.
