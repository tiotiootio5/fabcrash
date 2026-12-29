# Changelog

All notable changes to `fabcrash` are documented in this file.

## [1.3.3] - 2026-12-29

### Fixed
- `audit_mods.py` no longer counts `[INFO]` lines (library JARs without `fabric.mod.json` or 1–2 char class names) as warnings or fails `--strict` on them.
- `audit_mods.py` now reports unrecognized `breaks`/`conflicts` constraints on runtime targets (`minecraft`, `java`, `fabricloader`) as `[BREAKS_UNKNOWN]` / `[CONFLICTS_UNKNOWN]` instead of silently skipping them.
- `parse_log.py` now skips `com.mojang.` frames when picking the first mod frame in `"Uncaught exception in thread"` logs.
- `parse_log.py` raised its bounded warning-block and uncaught-stack scan limits to 50 lines while keeping memory usage fixed.
- `triage.py` now prints a runnable `omitted_note` command using the resolved `parse_log.py` path and `python` on Windows (`python3` elsewhere), and removes a dead `"mods"` warning-trimming branch.

### Changed
- `audit_mods.py` and `check_mrpack.py` now enforce actual decompressed byte limits during archive reads (not just ZIP header metadata), and `check_mrpack.py` warns on case-insensitive duplicate archive member names.
- `audit_configs.py` now skips symlinks and files larger than 8 MiB with a warning before reading them into memory.
- Updated `rules/AGENTS.md` to mention both `crashes.md` and `working.md`, and aligned the `[1.3.0]` changelog date to UTC (`2026-12-28`).
- Added `reach.py`, `assets/icon.svg`, and `CHANGELOG.md` to manifest file-existence tests.

## [1.3.2] - 2026-12-29

### Fixed
- `parse_log.py` now keeps `"Warnings were found!"` blocks (such as mod conflict warnings) as non-fatal `WARNING` lines even when the game exits normally.
- `"Uncaught exception in thread"` entries now include the exception name and the first mod stack frame (skipping standard JVM/Minecraft/Fabric frames).
- Repeated `[STDERR]` exceptions are now deduplicated to one entry with their repeat count and marked as `NON_FATAL`.
- Prevented already-deduplicated lines from reappearing as duplicate `CTX` entries.

### Changed
- GitHub Actions CI now uses a single workflow concurrency group so newer PR or `main` runs immediately cancel older queued runs.

## [1.3.1] - 2026-12-28

### Added
- Added `assets/icon.svg` and displayed it at the top of `README.md`.
- Added the `🧵💥 fabcrash v<version>` first-line chat header rule to `commands/fabcrash.md` and `skills/fabcrash/SKILL.md` (once per reply, never in `--json`, `crashes.md`, or `working.md`).

### Changed
- Calling `/fabcrash` with no argument now shows the header line and asks what to check (`log`, `mods/`, `config/`, or `.mrpack`) without running any script.

## [1.3.0] - 2026-12-28

### Added
- Separate `working.md` ledger for verified working and compatible mod versions, alongside `crashes.md` for resolved crashes and config-fixed conflicts.
- Windows (PowerShell) install commands alongside Linux/macOS commands in `README.md`.
- Note on `omitted_note` in `triage.py` output showing how many lines were trimmed and the `parse_log.py` command to inspect the rest.

### Changed
- `fabcrash` now saves resolved crashes, config-fixed conflicts, and verified working mod versions automatically and tells the user which file and folder were written.
- `README.md` now opens with a short Quick Start using `/fabcrash path/to/latest.log` and moves direct `python3` commands into a section for users who cloned the repo.
- Updated `SKILL.md` to explain that Android requires Python via Termux and to fall back to manual log reading when Python is unavailable.
- Updated `SKILL.md`, `references/scripts.md`, and `commands/fabcrash.md` to document both `crashes.md` and `working.md`.
- Reduced GitHub Actions CI to Ubuntu (Python 3.11–3.13) plus Windows and macOS (Python 3.12), with concurrency cancellation and a 5-minute timeout to avoid slow macOS queues.
- Linked Issues & Feedback in `README.md` directly to GitHub Issues.

### Fixed
- `parse_log.py` now keeps Fabric `"Incompatible mods found!"` details (`requires ... which is missing!` and `Install`/`Replace`/`Remove` suggestions) even when followed by a long stack trace.
- `triage.py` now keeps all 15 missing dependencies in `"Incompatible mods found!"` logs under default limits instead of cutting off early.

## [1.2.2] - 2026-12-27

### Changed
- Replaced the box-style `/fabcrash` activation banner with a compact plain-text status showing mode, installed version, planned work, and token warning.
- Clarified the three modes: `/fabcrash <target>` runs once (1x), `/fabcrash auto` enables monitoring for the current session, and `/fabcrash off` turns it off.

## [1.2.1] - 2026-12-27

### Added
- Session `/fabcrash status` control and archive/ledger safety limits.

### Changed
- Polished `/fabcrash auto` output and stability handling.

## [1.2.0] - 2026-12-27

### Added
- Optional read-only `reach.py` CLI for Modrinth API v2, GitHub issues/PRs, raw repo file reads, and endpoint `doctor` checks using Python stdlib only.
- Zalith Launcher Android data folder path in the launcher reference list.
- Two-path config conflict guidance (inspect provided config, or check the Minecraft folder and fall back to best available docs with an accuracy warning) using UTF-8 without BOM.

### Changed
- Renamed `search-fabric` skill to `search-fabcrash`.

### Fixed
- `reach.py github issues` now queries both issues and pull requests separately, respects `--state` and `--limit`, handles partial failures, and maps HTTP 422 to `INVALID_QUERY` with the original message.
- `reach.py github read` now resolves the repository's default branch when `--ref` is omitted and includes a fallback hint when endpoints cannot be reached.
- `parse_log.py` no longer flags `ClassNotFoundException` on `WARN` `"Error loading class"` lines as `API_MISMATCH`, marks `oshi` `IncompatibleClassChangeError` after processor-info warnings as non-fatal, reports clean `Stopping!` exits as normal, and keeps `CHAIN` strictly to stack-trace lines.
- `check_mrpack.py` now reports validation errors instead of crashing when `env.client` or `env.server` is a list or object.

## [1.1.0] - 2026-12-27

### Added
- Automatic Minecraft, Fabric Loader, and Java version detection from log headers in `triage.py`.
- `--java-version` and `--loader-version` compatibility checks in `audit_mods.py`.
- Cross-OS GitHub Actions CI covering Ubuntu, Windows, and macOS.

### Changed
- Expanded `search-fabcrash` guidance with search caps and untrusted-data safety rules.

### Fixed
- `parse_log.py` no longer reports native library names in normal info lines as crashes, detects `UnsupportedClassVersionError`, `ClassNotFoundException`, and extra Mixin errors, and avoids false silent-exit flags with `--tail 0`.
- `audit_mods.py` now reports corrupted or encrypted JARs as errors and continues auditing remaining mods.
- `check_mrpack.py` handles wrong field types safely and warns on untrusted download hosts.
- `ledger.py` appends new rows without rewriting existing file content.
