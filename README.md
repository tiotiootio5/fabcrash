# fabcrash

Universal Minecraft Fabric modpack crash diagnosis, mod conflict auditing, and maintenance plugin for **Antigravity**, **Claude Code**, and **Codex**.

![Python](https://img.shields.io/badge/Python-3.x%20stdlib-3776AB?logo=python&logoColor=white)
![Platforms](https://img.shields.io/badge/Agents-Antigravity%20%7C%20Claude%20Code%20%7C%20Codex-1f2937)
![License](https://img.shields.io/badge/License-All%20Rights%20Reserved-red)

## Features

- **Crash & log diagnosis** (`skills/fabcrash/SKILL.md` + `scripts/parse_log.py`) — stream-parses `latest.log`, `launcher_log.txt`, crash reports, and `hs_err_pid*.log` with exact line numbers, deduplication, exception chains, and separated evidence vs probable cause.
- **Mod & conflict auditing** (`scripts/audit_mods.py`) — checks duplicate mod IDs, `provides`, nested `META-INF/jars/` dependencies, Fabric version constraints (`depends`, `breaks`, `conflicts`), optional `--mc-version` compatibility, optional `--intermediary` heuristic, and lightweight class-name indicators (read-only; never executes JARs).
- **Config auditing** (`scripts/audit_configs.py`) — read-only validation for `.json`, `.toml` (stdlib `tomllib` on Python 3.11+), `options.txt` (`key:value` syntax & duplicate keys), UTF-8/BOM warnings, and empty/corrupted files. Unsupported formats (`.json5`, `.cfg`, `.yaml`, etc.) are reported as unsupported rather than invalid.
- **`.mrpack` validation** (`scripts/check_mrpack.py`) — validates MRPACK v1 structure (`formatVersion`, `game`, safe relative paths, zip CRC integrity, duplicate paths, `fileSize`, `hashes.sha1`, `hashes.sha512`, URLs, and optional `env`).
- **Safe update workflow** — prefers stable `release` builds over `beta`/`alpha`, with stepwise rollback (`de-conflict config → downgrade 1 step → replace/remove`).
- **Crash ledger template** (`skills/fabcrash/references/crash-ledger-template.md`) — reusable `crashes.md` table (updates `crashes.md` on disk in local coding agents; stays in chat memory in chat-only environments like Claude.ai).
- **Built-in research skill** (`skills/search-fabric/SKILL.md`) — prioritizes official GitHub repos, Modrinth, and CurseForge using the host agent's native search tools; distinguishes confirmed fixes from speculation and asks permission before modifying files.
- **Normal, readable configs** — zero minifying, zero forced formatting quirks.

## Quick Usage (Scripts)

All scripts require **Python 3 stdlib only** (no `pip install`, no network calls) and support `--json` for structured output:

```bash
# Stream-parse a log or crash report
python3 skills/fabcrash/scripts/parse_log.py path/to/latest.log

# Audit a Fabric mods/ folder (optional --mc-version and --intermediary)
python3 skills/fabcrash/scripts/audit_mods.py path/to/mods --mc-version 1.21.1

# Validate JSON/TOML configs (read-only; never modifies or minifies)
python3 skills/fabcrash/scripts/audit_configs.py path/to/config

# Validate a Modrinth .mrpack archive or modrinth.index.json
python3 skills/fabcrash/scripts/check_mrpack.py path/to/pack.mrpack
```

## Running Tests

```bash
python3 -m unittest discover -s tests -v
```

## Structure

```text
fabcrash/
├── plugin.json                     # Antigravity manifest
├── .claude-plugin/                 # Claude Code plugin & marketplace manifests
├── .codex-plugin/                  # Codex plugin manifest
├── .github/
│   ├── ISSUE_TEMPLATE/             # Bug report & feature request forms
│   └── workflows/ci.yml            # Python 3.11-3.13 syntax, manifest & test CI
├── rules/AGENTS.md                 # On-demand trigger rule (alwaysApply: false)
├── skills/
│   ├── fabcrash/
│   │   ├── SKILL.md
│   │   ├── references/crash-ledger-template.md
│   │   └── scripts/
│   │       ├── audit_configs.py
│   │       ├── audit_mods.py
│   │       ├── check_mrpack.py
│   │       └── parse_log.py
│   └── search-fabric/
│       └── SKILL.md
└── tests/                          # unittest suite (stdlib only)
```

## Installation

### Antigravity

```bash
mkdir -p ~/.gemini/config/plugins/fabcrash
cp -R plugin.json rules skills ~/.gemini/config/plugins/fabcrash/
```

### Claude Code

**Via marketplace (recommended):**

```text
/plugin marketplace add tiotiootio5/fabcrash
/plugin install fabcrash@fabcrash-marketplace
```

**Or manual skill copy:**

```bash
mkdir -p ~/.claude/skills
cp -R skills/fabcrash skills/search-fabric ~/.claude/skills/
```

### Codex

```bash
mkdir -p ~/.codex/skills
cp -R skills/fabcrash skills/search-fabric ~/.codex/skills/
```

*(For newer Codex setups, you can use `~/.agents/skills/` instead — avoid installing in both locations at once to prevent duplicates.)*

## Issues & Feedback

Found a bug in the plugin or have a feature idea? Open an issue using the templates in [`.github/ISSUE_TEMPLATE/`](.github/ISSUE_TEMPLATE/) — please note that blank issues are disabled so reports stay clear and reproducible.

## License

All Rights Reserved — Copyright (c) 2026 `tiotiootio5`. See [LICENSE](LICENSE). Personal installation and use are permitted; copying, modifying, or redistributing is prohibited without prior written permission.
