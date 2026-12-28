<img src="assets/icon.svg" alt="fabcrash icon" width="72" height="72" align="left">

# fabcrash

Find the real cause of a Minecraft Fabric crash before your AI agent blames the last mod in the log.

<br clear="left"/>

`fabcrash` is a read-only CLI tool and agent plugin (v1.3.1) for **Antigravity**, **Claude Code**, **Codex**, **Cursor**, and other `AGENTS.md`-compatible agents. It uses **Python 3 stdlib only** — no `pip install`, no API key, and it never runs mod JARs or edits your configs.

![Version](https://img.shields.io/badge/Version-1.3.1-0969da)
![Python](https://img.shields.io/badge/Python-3.11%E2%80%933.13%20stdlib-3776AB?logo=python&logoColor=white)
![Agents](https://img.shields.io/badge/Agents-Antigravity%20%7C%20Claude%20Code%20%7C%20Codex%20%7C%20Cursor-1f2937)
![Tests](https://img.shields.io/badge/Tests-73%20passing-2ea44f)
![License](https://img.shields.io/badge/License-All%20Rights%20Reserved-red)

## Quick Start

**Requirements:**
- **Python 3.11+** (Windows, Linux, or macOS). On Windows, use `py -3` or `python` instead of `python3`.
- On **Android**, install Python via **Termux**. Launcher folders (such as PojavLauncher or Zalith Launcher) do not include Python on their own.

**1. Install** (see [Install](#install) below for other agents and Windows PowerShell):

```text
/plugin marketplace add tiotiootio5/fabcrash
/plugin install fabcrash@fabcrash-marketplace
```

**2. Run one example** in your AI chat (no local `skills/` folder needed):

```text
/fabcrash path/to/latest.log
```

**3. Example result:**

```text
== latest.log (72 lines, 3 matched line(s)) ==
--- Assessment ---
  - Confirmed evidence: Fabric dependency/compatibility error lines detected (3).
  - Probable cause: Missing required mod, incompatible version range, or declared breaks/conflicts.
  - Unknown / caution: Do not automatically blame the last mod mentioned in a log without matching stack/mixin evidence.
--- Actionable Lines (deduplicated) ---
L2 [DEPENDENCY_ERROR]: [12:00:01] [main/ERROR]: Incompatible mods found!
L5 [DEPENDENCY_ERROR]: 	 - Install fabric-api, version 0.100.0 or later.
L7 [DEPENDENCY_ERROR]: 	 - Mod 'Example Mod' (examplemod) 1.0.0 requires any version of fabric-api, which is missing!
```

*(If you cloned this repo and want to run the `python3` scripts directly, see [CLI Commands (If You Cloned the Repo)](#cli-commands-if-you-cloned-the-repo) below.)*

## Install

### Antigravity

**Linux / macOS:**

```bash
mkdir -p ~/.gemini/config/plugins/fabcrash
cp -R plugin.json rules skills commands ~/.gemini/config/plugins/fabcrash/
```

**Windows (PowerShell):**

```powershell
New-Item -ItemType Directory -Force "$HOME\.gemini\config\plugins\fabcrash" | Out-Null
Copy-Item -Recurse -Force plugin.json, rules, skills, commands "$HOME\.gemini\config\plugins\fabcrash\"
```

### Claude Code

**Via marketplace (recommended):**

```text
/plugin marketplace add tiotiootio5/fabcrash
/plugin install fabcrash@fabcrash-marketplace
```

**Or manual copy (Linux / macOS):**

```bash
mkdir -p ~/.claude/skills
cp -R skills/fabcrash skills/search-fabcrash ~/.claude/skills/
```

**Or manual copy (Windows PowerShell):**

```powershell
New-Item -ItemType Directory -Force "$HOME\.claude\skills" | Out-Null
Copy-Item -Recurse -Force skills\fabcrash, skills\search-fabcrash "$HOME\.claude\skills\"
```

### Codex

**Linux / macOS:**

```bash
mkdir -p ~/.agents/skills
cp -R skills/fabcrash skills/search-fabcrash ~/.agents/skills/
```

**Windows (PowerShell):**

```powershell
New-Item -ItemType Directory -Force "$HOME\.agents\skills" | Out-Null
Copy-Item -Recurse -Force skills\fabcrash, skills\search-fabcrash "$HOME\.agents\skills\"
```

*(For legacy Codex setups, use `~/.codex/skills/` instead — avoid installing in both locations at once to prevent duplicate skills. `.codex-plugin/plugin.json` is also included at the repository root for Codex plugin bundles.)*

### Cursor

**Linux / macOS:**

```bash
mkdir -p ~/.cursor/skills
cp -R skills/fabcrash skills/search-fabcrash ~/.cursor/skills/
```

**Windows (PowerShell):**

```powershell
New-Item -ItemType Directory -Force "$HOME\.cursor\skills" | Out-Null
Copy-Item -Recurse -Force skills\fabcrash, skills\search-fabcrash "$HOME\.cursor\skills\"
```

*(Cursor also loads skills from `~/.agents/skills/` and `~/.claude/skills/`.)*

### Other `AGENTS.md`-Compatible Agents

Copy `skills/fabcrash` and `skills/search-fabcrash` into `.agents/skills/` (or `~/.agents/skills/`) and include `rules/AGENTS.md`.

## Invoking `fabcrash`

Invocation syntax follows each platform's convention:

- **Claude Code & Cursor:** `/fabcrash latest.log`, `/fabcrash mods/ --mc-version 1.21.1`, `/fabcrash config/`, `/fabcrash pack.mrpack`, `/fabcrash auto`, `/fabcrash status`, or `/fabcrash off`
- **Codex:** `$fabcrash` (or automatic skill discovery when working on Fabric files)
- **Antigravity & `AGENTS.md` agents:** automatic skill discovery via `rules/AGENTS.md` (or ask the agent to run `fabcrash` / `triage.py`)

Running `/fabcrash <target>` is **one-shot (1x only)** and does not turn on auto mode. `/fabcrash auto` turns on monitoring for the **current chat session**, prints a short status with the installed version, and runs one initial triage. Use `/fabcrash status` to check whether auto mode is on or off, or `/fabcrash off` to stop it. Auto mode does not poll files or continue into future sessions. `rules/AGENTS.md` stays `alwaysApply: false` by default.

> **Token Warning:** While auto mode is active, the assistant watches Fabric-related context in the conversation and may use extra tokens. It does not make background network requests to check plugin updates.

## CLI Commands (If You Cloned the Repo)

Scripts work from any working directory. On **Windows**, replace `python3` with `py -3` or `python`. Only `ledger.py` writes files (`crashes.md` / `working.md`).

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

# 7. Optional read-only Modrinth / GitHub lookup (HTTP GET only, allowlisted hosts)
python3 skills/fabcrash/scripts/reach.py modrinth versions sodium --mc 1.21.1 --channel release
```

## Why People Use It

Pasting a 2,000-line `latest.log` into an AI chat wastes context and often leads to guesswork. `fabcrash` filters the log first and separates **confirmed evidence** from **probable cause**:

- Prioritizes high-signal crash lines (`DEPENDENCY_ERROR`, `MIXIN_FAILURE`, `API_MISMATCH`, `NATIVE_JVM_CRASH`, `OUT_OF_MEMORY`, `Caused by:`) over generic `ERROR` spam under both `--max-hits` and `--max-chars`
- Keeps Fabric `"Incompatible mods found!"` details (`requires ... which is missing!` and `- Install`/`Replace`/`Remove` suggestions) even when followed by a long stack trace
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
| `skills/fabcrash/scripts/ledger.py` | Append-only writer for `crashes.md` (resolved crashes/conflicts) and `working.md` (verified working mods); rejects duplicates without rewriting existing content |
| `skills/fabcrash/scripts/reach.py` | Optional read-only HTTP `GET` lookup CLI for Modrinth API v2, GitHub issues/PRs, raw repo files, and `doctor`; allowlisted HTTPS hosts only, zero API keys |
| `skills/fabcrash/SKILL.md` | Guided triage workflow, safe fix order (`install dependency → de-conflict config → update mod → downgrade 1 step → replace/remove`), and ledger rules |
| `skills/search-fabcrash/SKILL.md` | Automatic research workflow (capped at 5 web searches / 3 repo file fetches, treats web content as untrusted data) targeting official GitHub repos, Modrinth, CurseForge, and Fabric docs |

## Run Tests

```bash
python3 -m unittest discover -s tests -v
```

Currently **73/73 tests pass** using Python stdlib only. GitHub Actions CI is configured for manifest validation, Python syntax checks, and the full unittest suite on `ubuntu-latest` (Python 3.11–3.13), `windows-latest` (Python 3.12), and `macos-latest` (Python 3.12).

## Structure

```text
fabcrash/
├── plugin.json                              # Antigravity manifest
├── .claude-plugin/                          # Claude Code plugin & marketplace manifests
├── .codex-plugin/                           # Codex plugin manifest
├── .github/
│   ├── ISSUE_TEMPLATE/                      # Bug report & feature request forms
│   └── workflows/ci.yml                     # Ubuntu 3.11-3.13 + Windows/macOS 3.12 CI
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
└── tests/                                   # 73 unittest cases (stdlib only)
```

## Changelog

See [CHANGELOG.md](CHANGELOG.md) for release notes.

## Issues & Feedback

Found a bug in the plugin or have a feature idea? Open an issue on [GitHub Issues](https://github.com/tiotiootio5/fabcrash/issues). Blank issues are disabled so reports stay reproducible.

## License

All Rights Reserved — Copyright (c) 2026 `tiotiootio5`. See [LICENSE](LICENSE). Personal installation and use are permitted; copying, modifying, or redistributing is prohibited without prior written permission.