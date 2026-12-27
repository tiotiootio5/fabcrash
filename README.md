# fabcrash

Find the real cause of a Minecraft Fabric crash before your AI agent blames the last mod in the log.

`fabcrash` is a read-only CLI and agent plugin for **Antigravity**, **Claude Code**, and **Codex**. It stream-parses Fabric logs, audits mod conflicts and nested dependencies, validates configs and `.mrpack` archives, and outputs compact text or `--json` using **Python 3 stdlib only**.

![Python](https://img.shields.io/badge/Python-3.x%20stdlib-3776AB?logo=python&logoColor=white)
![Agents](https://img.shields.io/badge/Agents-Antigravity%20%7C%20Claude%20Code%20%7C%20Codex-1f2937)
![Tests](https://img.shields.io/badge/Tests-31%20passing-2ea44f)
![License](https://img.shields.io/badge/License-All%20Rights%20Reserved-red)

## Try It in 5 Seconds

No `pip install`. No API key. Never executes JARs or modifies your configs.

```bash
# 1. Extract the real crash lines, exception chain, and line numbers
python3 skills/fabcrash/scripts/parse_log.py path/to/latest.log --json

# 2. Audit mods/ for duplicates, breaks/conflicts, nested JiJ, and MC version mismatches
python3 skills/fabcrash/scripts/audit_mods.py path/to/mods --mc-version 1.21.1 --json

# 3. Validate .json, .toml, and options.txt (read-only; never minifies)
python3 skills/fabcrash/scripts/audit_configs.py path/to/config --json

# 4. Validate a Modrinth .mrpack archive or modrinth.index.json
python3 skills/fabcrash/scripts/check_mrpack.py path/to/pack.mrpack --json
```

## Why People Use It

Pasting a 2,000-line `latest.log` into an AI chat wastes context and often leads to guesswork. `fabcrash` filters the log first and separates **confirmed evidence** from **probable cause**:

- Exact line numbers (`L120 [MIXIN_FAILURE]: ...`) with deduplication (`[x3]`) and stack-chain context
- Handles `latest.log`, `launcher_log.txt`, crash reports, silent exits, and `hs_err_pid*.log` dumps
- Detects OpenGL and Vulkan native driver crashes (`libGL`, `libvulkan`, `nvoglv64`, `nvoglv32`, `atio6axx`, `igxelpicd64`, `igvk64`, `amdvlk64`, `amdvlk32`, `vulkan-1.dll`, `vkCreateDevice`)
- Evaluates Fabric version constraints (`depends`, `breaks`, `conflicts`, `provides`) and nested `META-INF/jars/` without running mod code
- Checks `options.txt` for missing `:` syntax errors and duplicate keys, and flags unreadable/BOM JSON and TOML files

## What's Inside

| Script / Skill | What it checks |
| --- | --- |
| `skills/fabcrash/scripts/parse_log.py` | Stream-parses logs, crash reports, and `hs_err_pid*.log` with dedup, exception chains, and `--json` |
| `skills/fabcrash/scripts/audit_mods.py` | Duplicate mod IDs, `provides`, nested JiJ deps, `depends`/`breaks`/`conflicts`, `--mc-version`, optional `--intermediary`, and `[INDICATOR:HIGH/LOW]` checks |
| `skills/fabcrash/scripts/audit_configs.py` | Read-only validator for `.json`, `.toml` (`tomllib` on Python 3.11+), and `options.txt`; unsupported formats (`.json5`, `.cfg`, `.yaml`) are reported as `[UNSUPPORTED]` |
| `skills/fabcrash/scripts/check_mrpack.py` | MRPACK v1 validation: safe relative paths, zip-slip protection, CRC integrity, `fileSize`, SHA-1/SHA-512 hashes, URLs, and optional `env` |
| `skills/fabcrash/SKILL.md` | Guided triage workflow, safe update order (stable release first, `config → downgrade 1 step → replace/remove`), and `crashes.md` ledger with duplicate checking |
| `skills/search-fabric/SKILL.md` | Research workflow targeting official GitHub Issues, Modrinth, CurseForge, and Fabric docs before editing any file |

## Slash Command (`/fabcrash`)

After installing the plugin, invoke `/fabcrash` directly inside **Claude Code**, **Antigravity**, or **Codex**:

```text
/fabcrash latest.log
/fabcrash mods/ --mc-version 1.21.1
/fabcrash config/
/fabcrash pack.mrpack
/fabcrash auto
```

- Targeted commands (`/fabcrash latest.log`, `mods/`, `config/`, `pack.mrpack`) run only the matching read-only script with `--json`.
- `/fabcrash auto` turns on auto-diagnosis for the current session: it scans whatever Fabric files exist in the workspace and checks future Fabric errors automatically (**token warning:** uses extra tokens in long sessions).

## Install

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

*(For newer Codex setups, you can use `~/.agents/skills/` instead. Avoid installing in both locations at once to prevent duplicate triggers.)*

## Token-Friendly Default & `/fabcrash auto`

`rules/AGENTS.md` stays `alwaysApply: false` by default, so `fabcrash` costs zero idle tokens in unrelated chats.

> **Token Warning:** Running `/fabcrash auto` (or changing `alwaysApply` to `true`) enables automatic Fabric checks across the session and **can drain extra tokens**, especially in long chats. Use targeted commands like `/fabcrash latest.log` when you want the lowest token usage.

All four scripts support `--json` (compact single-line output), and `parse_log.py` supports `--lines START-END` plus `--max-chars`. For `/fabcrash auto`, `skills/fabcrash/scripts/triage.py` runs all matching checks in one compact call.

## Run Tests

```bash
python3 -m unittest discover -s tests -v
```

Currently **31/31 tests pass** using Python stdlib only. CI runs syntax checks, manifest validation, and the full test suite on Python 3.11, 3.12, and 3.13.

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

## Issues & Feedback

Found a bug or have a feature idea? Open an issue using the templates in [`.github/ISSUE_TEMPLATE/`](.github/ISSUE_TEMPLATE/). Blank issues are disabled so reports stay reproducible.

## License

All Rights Reserved — Copyright (c) 2026 `tiotiootio5`. See [LICENSE](LICENSE). Personal installation and use are permitted; copying, modifying, or redistributing is prohibited without prior written permission.