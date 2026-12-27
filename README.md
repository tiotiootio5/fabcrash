# fabric-modpack-helper

Universal Minecraft Fabric modpack troubleshooting, auditing, and maintenance plugin for **Antigravity**, **Claude Code**, and **Codex**.

## What It Includes

- **Crash & conflict workflow** (`SKILL.md` + `rules/AGENTS.md`): classifies Fabric dependency errors, API mismatches, Mixin failures, native `hs_err_pid` GPU crashes, and hidden silent exits.
- **Versioned crash ledger** (`references/crash-ledger-template.md`): structured `crashes.md` template by MC version, Fabric Loader, mod version, scope, root cause, fix, and log evidence.
- **Python 3 stdlib scripts** (`skills/fabric-modpack-helper/scripts/`, zero external dependencies):
  - `audit_mods.py` — detects duplicate mod IDs, declared `breaks`/`conflicts`, and optional missing `intermediary` bytecode symbols.
  - `verify_configs.py` — checks UTF-8 No-BOM, valid JSON, zero trailing blank lines, and multi-line TOML formatting.
  - `minify_json.py` — minifies `.json` files to single-line UTF-8 No-BOM with zero trailing newline.
  - `check_mrpack.py` — validates `.mrpack` `modrinth.index.json` `fileSize`, `sha1`, and `sha512` fields.
  - `verify_lang.py` — checks locale JSON files against `en_us.json` for missing/extra keys.

## Installation

### Antigravity

Copy this repository to `~/.gemini/config/plugins/fabric-modpack-helper/`:

```bash
mkdir -p ~/.gemini/config/plugins/fabric-modpack-helper
cp -R plugin.json rules skills ~/.gemini/config/plugins/fabric-modpack-helper/
```

### Claude Code

Copy the skill folder to `~/.claude/skills/fabric-modpack-helper/`:

```bash
mkdir -p ~/.claude/skills
cp -R skills/fabric-modpack-helper ~/.claude/skills/fabric-modpack-helper
```

### Codex

Copy the skill folder to `~/.codex/skills/fabric-modpack-helper/`:

```bash
mkdir -p ~/.codex/skills
cp -R skills/fabric-modpack-helper ~/.codex/skills/fabric-modpack-helper
```
