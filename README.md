# fabcrash

Universal Minecraft Fabric modpack crash diagnosis, mod conflict auditing, and maintenance plugin for **Antigravity**, **Claude Code**, and **Codex**.

![Python](https://img.shields.io/badge/Python-3.x%20stdlib-3776AB?logo=python&logoColor=white)
![Platforms](https://img.shields.io/badge/Agents-Antigravity%20%7C%20Claude%20Code%20%7C%20Codex-1f2937)
![License](https://img.shields.io/badge/License-All%20Rights%20Reserved-red)

## Features

- **Crash & log diagnosis** (`skills/fabcrash/SKILL.md` + `scripts/parse_log.py`) — classifies Fabric dependency errors, API/version mismatches, Mixin failures, native `hs_err_pid*.log` GPU/driver crashes, and silent exits.
- **Mod & conflict auditing** (`scripts/audit_mods.py`) — detects duplicate mod IDs, declared `breaks`/`conflicts`, optional missing `intermediary` bytecode symbols, and basic suspicious class names.
- **`.mrpack` validation** (`scripts/check_mrpack.py`) — checks `modrinth.index.json` JSON validity plus `fileSize`, `hashes.sha1`, and `hashes.sha512` on every `files[]` entry.
- **Safe update workflow** — prefers stable `release` builds over `beta`/`alpha`, with stepwise rollback (`de-conflict config → downgrade 1 step → replace/remove`).
- **Crash ledger template** (`skills/fabcrash/references/crash-ledger-template.md`) — reusable `crashes.md` table for tracking resolved crashes by MC version and mod version.
- **Built-in research skill** (`skills/search-fabric/SKILL.md`) — gathers upstream context from GitHub Issues, Modrinth, CurseForge, and changelogs using the host agent's native search tools (no API keys or external packages).
- **Normal, readable configs** — zero minifying, zero forced formatting quirks.

## Quick Usage (Scripts)

All scripts require **Python 3 stdlib only** (no `pip install`, no network calls):

```bash
# Extract actionable errors & tail lines from a log or crash report
python3 skills/fabcrash/scripts/parse_log.py path/to/latest.log

# Audit a Fabric mods/ folder (add --intermediary <jar> for cross-version checks)
python3 skills/fabcrash/scripts/audit_mods.py path/to/mods

# Validate a Modrinth .mrpack archive or modrinth.index.json
python3 skills/fabcrash/scripts/check_mrpack.py path/to/pack.mrpack
```

## Structure

```text
fabcrash/
├── plugin.json                     # Antigravity manifest
├── .claude-plugin/                 # Claude Code plugin & marketplace manifests
├── .codex-plugin/                  # Codex plugin manifest
├── .github/ISSUE_TEMPLATE/         # Bug report & feature request forms
├── rules/AGENTS.md                 # On-demand trigger rule (alwaysApply: false)
└── skills/
    ├── fabcrash/
    │   ├── SKILL.md
    │   ├── references/crash-ledger-template.md
    │   └── scripts/
    │       ├── audit_mods.py
    │       ├── check_mrpack.py
    │       └── parse_log.py
    └── search-fabric/
        └── SKILL.md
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
