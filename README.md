# fabcrash

Find the real cause of a Minecraft Fabric crash before your AI agent blames the last mod in the log.

`fabcrash` is a read-only CLI and agent plugin (v1.2.1) for **Antigravity**, **Claude Code**, **Codex**, **Cursor**, and other `AGENTS.md`-compatible agents across **Windows**, **Linux**, **macOS**, and **Android launcher folders (e.g., PojavLauncher, Zalith Launcher)**. It stream-parses Fabric logs, audits mod conflicts and nested dependencies, validates configs and `.mrpack` archives, and includes an optional `reach.py` HTTP `GET` lookup CLI for Modrinth/GitHub using **Python 3 stdlib only**. Only `ledger.py` writes a file (`crashes.md`).

![Version](https://img.shields.io/badge/Version-1.2.1-0969da)
![Python](https://img.shields.io/badge/Python-3.11%E2%80%933.13%20stdlib-3776AB?logo=python&logoColor=white)
![Agents](https://img.shields.io/badge/Agents-Antigravity%20%7C%20Claude%20Code%20%7C%20Codex%20%7C%20Cursor-1f2937)
![Tests](https://img.shields.io/badge/Tests-69%20passing-2ea44f)
![License](https://img.shields.io/badge/License-All%20Rights%20Reserved-red)

## Try It in 5 Seconds

No `pip install`. No API key. Never executes JARs or modifies your configs. On **Windows**, replace `python3` with `py -3` or `python`. Scripts work from any working directory.

```bash
# 1. One-shot triage (auto-detects MC, Loader, and Java versions from logs)
python3 skills/fabcrash/scripts/triage.py path/to/instance

# 2. Extract the real crash lines, exception chain, and line numbers
python3 skills/fabcrash/scripts/parse_log.py path/to/latest.log --json

# 3. Audit mods/ for duplicates, breaks/conflicts, nested JiJ, and MC/Loader/Java compatibility
python3 skills/fabcrash/scripts/audit_mods.py path/to/mods --mc-version 1.21.1 --loader-version 0.16.10 --java-version 21 --json

# 4. Validate .json, .toml, and options.txt (read-only; never minifies)
python3 skills/fabcrash/scripts/audit_configs.py path/to/config --json

# 5. Validate a Modrinth .mrpack archive or modrinth.index.json
python3 skills/fabcrash/scripts/check_mrpack.py path/to/pack.mrpack --json

# 6. Append a resolved crash to crashes.md (append-only, rejects duplicates)
python3 skills/fabcrash/scripts/ledger.py crashes.md --mc-version 1.21.1 --loader 0.16.10 --mod "sodium 0.6.0" --scope Universal --root-cause "MixinApplyError on WorldRendererMixin" --fix "Update sodium" --evidence "latest.log:L120"
```

## Why People Use It

Pasting a 2,000-line `latest.log` into an AI chat wastes context and often leads to guesswork. `fabcrash` filters the log first and separates **confirmed evidence** from **probable cause**:

- Prioritizes high-signal crash lines (`DEPENDENCY_ERROR`, `MIXIN_FAILURE`, `API_MISMATCH`, `NATIVE_JVM_CRASH`, `OUT_OF_MEMORY`, `Caused by:`) over generic `ERROR` spam under both `--max-hits` and `--max-chars`
- Detects `UnsupportedClassVersionError`, `ClassNotFoundException`, `InvalidMixinException`, `Mixin apply ... failed`, and OpenGL/Vulkan native driver crashes (only with crash context, not normal startup info lines)
- Handles `latest.log`, `latestlog.txt` (PojavLauncher), `launcher_log.txt`, crash reports, silent exits (including `--tail 0`), and `hs_err_pid*.log` dumps
- Evaluates Fabric version constraints (`depends`, `breaks`, `conflicts`, `provides`) for `minecraft`, `fabricloader`, `java`, and recursive nested `META-INF/jars/` (max depth 4) without running mod code
- Checks `options.txt`, `.toml`, and `.json` (JSON with comments is reported as `[WARNING]` if valid after stripping comments)

## What's Inside

| Script / Skill | What it does |
| --- | --- |
| `skills/fabcrash/scripts/triage.py` | One-shot read-only runner for `/fabcrash auto`; auto-detects MC, Loader, and Java versions from logs and checks `.minecraft/` / `minecraft/` / PojavLauncher `latestlog.txt` |
| `skills/fabcrash/scripts/parse_log.py` | Stream-parses logs, crash reports, and `hs_err_pid*.log` with priority preservation, dedup, exception chains, `--lines START-END`, and `--json` |
| `skills/fabcrash/scripts/audit_mods.py` | Duplicate mod IDs, `provides`, recursive nested JiJ deps, `depends`/`breaks`/`conflicts`, `--mc-version`, `--loader-version`, `--java-version`, optional `--intermediary` heuristic, and `[INDICATOR:HIGH/LOW]` checks |
| `skills/fabcrash/scripts/audit_configs.py` | Read-only validator for `.json` (comment warning), `.toml` (`tomllib` on Python 3.11+), and `options.txt`; unsupported formats (`.json5`, `.cfg`, `.yaml`) are reported as `[UNSUPPORTED]` |
| `skills/fabcrash/scripts/check_mrpack.py` | MRPACK v1 validation: safe relative paths, zip-slip protection, CRC integrity, `fileSize`, SHA-1/SHA-512 hashes, trusted download host warnings, and optional `env` |
| `skills/fabcrash/scripts/ledger.py` | Append-only `crashes.md` writer that rejects duplicate `(MC Version, Mod & Version, Root Cause)` rows without rewriting existing content |
| `skills/fabcrash/scripts/reach.py` | Optional read-only HTTP `GET` lookup CLI (Agent-Reach-style JSON envelope) for Modrinth API v2, GitHub issues, raw repo files, and `doctor`; allowlisted HTTPS hosts only, zero API keys |
| `skills/fabcrash/SKILL.md` | Guided triage workflow, safe fix order (`install dependency → de-conflict config → update mod → downgrade 1 step → replace/remove`), and `crashes.md` ledger rules |
| `skills/search-fabcrash/SKILL.md` | Automatic research brain (capped at 5 web searches / 3 repo file fetches, treats web content as untrusted data) targeting official GitHub repos, Modrinth, CurseForge, and Fabric docs |

## Invoking `fabcrash`

Invocation syntax follows each platform's official convention:

- **Claude Code & Cursor:** `/fabcrash latest.log`, `/fabcrash mods/ --mc-version 1.21.1`, `/fabcrash config/`, `/fabcrash pack.mrpack`, `/fabcrash auto`, `/fabcrash status`, or `/fabcrash off`
- **Codex:** `$fabcrash` (or automatic skill discovery when working on Fabric files)
- **Antigravity & `AGENTS.md` agents:** automatic skill discovery via `rules/AGENTS.md` (or ask the agent to run `fabcrash` / `triage.py`)

`/fabcrash auto` enables monitoring for the **current chat session**, shows a terminal-style banner with the installed version, and runs one initial triage. Use `/fabcrash status` to check the state or `/fabcrash off` to turn monitoring off; direct requests still work while it is off. Auto mode does not poll files or continue into future sessions. `rules/AGENTS.md` stays `alwaysApply: false` by default.

> **Token Warning:** While auto mode is active, the assistant watches Fabric-related context in the conversation and may use extra tokens. It does not make background network requests to check plugin updates; it announces a newer version only when confirmed from an official source.

## Install

### Antigravity

```bash
mkdir -p ~/.gemini/config/plugins/fabcrash
cp -R plugin.json rules skills commands ~/.gemini/config/plugins/fabcrash/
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
cp -R skills/fabcrash skills/search-fabcrash ~/.claude/skills/
```

### Codex

```bash
mkdir -p ~/.agents/skills
cp -R skills/fabcrash skills/search-fabcrash ~/.agents/skills/
```

*(For legacy Codex setups, use `~/.codex/skills/` instead — avoid installing in both locations at once to prevent duplicate skills. `.codex-plugin/plugin.json` is also included at the repository root for Codex plugin bundles.)*

### Cursor

```bash
mkdir -p ~/.cursor/skills
cp -R skills/fabcrash skills/search-fabcrash ~/.cursor/skills/
```

*(Cursor also loads skills from `~/.agents/skills/` and `~/.claude/skills/`.)*

### Other `AGENTS.md`-Compatible Agents

Copy `skills/fabcrash` and `skills/search-fabcrash` into `.agents/skills/` (or `~/.agents/skills/`) and include `rules/AGENTS.md`.

## Run Tests

```bash
python3 -m unittest discover -s tests -v
```

Currently **64/64 tests pass** using Python stdlib only. GitHub Actions CI runs manifest validation, Python syntax checks, and the full unittest suite across `ubuntu-latest`, `windows-latest`, and `macos-latest` on Python 3.11, 3.12, and 3.13.

## Structure

```text
fabcrash/
├── plugin.json                              # Antigravity manifest
├── .claude-plugin/                          # Claude Code plugin & marketplace manifests
├── .codex-plugin/                           # Codex plugin manifest
├── .github/
│   ├── ISSUE_TEMPLATE/                      # Bug report & feature request forms
│   └── workflows/ci.yml                     # Ubuntu/Windows/macOS x Python 3.11-3.13 CI
├── commands/
│   └── fabcrash.md                          # /fabcrash slash command definition
├── rules/
│   └── AGENTS.md                            # On-demand trigger rule (alwaysApply: false)
├── skills/
│   ├── fabcrash/
│   │   ├── SKILL.md
│   │   ├── references/
│   │   │   ├── crash-ledger-template.md
│   │   │   └── scripts.md
│   │   └── scripts/
│   │       ├── audit_configs.py
│   │       ├── audit_mods.py
│   │       ├── check_mrpack.py
│   │       ├── ledger.py
│   │       ├── parse_log.py
│   │       ├── reach.py
│   │       └── triage.py
│   └── search-fabcrash/
│       └── SKILL.md
└── tests/                                   # 64 unittest cases (stdlib only)
```

## Issues & Feedback

Found a bug in the plugin or have a feature idea? Open an issue using the templates in [`.github/ISSUE_TEMPLATE/`](.github/ISSUE_TEMPLATE/). Blank issues are disabled so reports stay reproducible.

## License

All Rights Reserved — Copyright (c) 2026 `tiotiootio5`. See [LICENSE](LICENSE). Personal installation and use are permitted; copying, modifying, or redistributing is prohibited without prior written permission.