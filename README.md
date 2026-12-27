# fabric-modpack-helper

Universal Minecraft Fabric modpack troubleshooting, auditing, and maintenance plugin for **Antigravity**, **Claude Code**, and **Codex**.

## What It Includes

- **Crash & conflict workflow** (`skills/fabric-modpack-helper/SKILL.md` + `rules/AGENTS.md`): classifies Fabric dependency errors, API mismatches, Mixin failures, native `hs_err_pid` GPU crashes, and silent/truncated exits.
- **Built-in research skill** (`skills/search-fabric/SKILL.md`): gathers upstream crash info, GitHub Issues, Modrinth/CurseForge compatibility, and changelogs using the host agent's native web search/fetch tools (no API keys or extra dependencies).
- **Optional crash ledger** (`references/crash-ledger-template.md`): structured `crashes.md` template (used only if `crashes.md` exists or you ask to log crashes).
- **Python 3 stdlib scripts** (`skills/fabric-modpack-helper/scripts/`, zero external dependencies):
  - `diagnose.py` — classifies `latest.log`, `crash-reports/`, and `hs_err_pid*.log`.
  - `mods.py` — detects duplicate mod IDs, declared `breaks`/`conflicts`, and optional missing `intermediary` bytecode symbols.
  - `config.py` — validates UTF-8 No-BOM, JSON syntax, and multi-line TOML (`check`), formats readable JSON (`format`), or compacts JSON only when explicitly requested (`compact`).
  - `mrpack.py` — validates `.mrpack` `modrinth.index.json` `fileSize`, `sha1`, and `sha512` fields.
- **Cross-platform manifests**:
  - `plugin.json` (Antigravity)
  - `.claude-plugin/plugin.json` & `.claude-plugin/marketplace.json` (Claude Code)
  - `.codex-plugin/plugin.json` (Codex)

## Installation

### Antigravity

Copy the plugin files to `~/.gemini/config/plugins/fabric-modpack-helper/`:

```bash
mkdir -p ~/.gemini/config/plugins/fabric-modpack-helper
cp -R plugin.json rules skills ~/.gemini/config/plugins/fabric-modpack-helper/
```

### Claude Code

**As a plugin (recommended):**

```text
/plugin marketplace add tiotiootio5/plugin
/plugin install fabric-modpack-helper@fabric-modpack-helper-marketplace
```

**Or as standalone skills:**

```bash
mkdir -p ~/.claude/skills
cp -R skills/fabric-modpack-helper skills/search-fabric ~/.claude/skills/
```

### Codex

**As skills (recommended):**

```bash
mkdir -p ~/.agents/skills
cp -R skills/fabric-modpack-helper skills/search-fabric ~/.agents/skills/
```

For legacy Codex setups, copy into `~/.codex/skills/` instead (do **not** install into both `~/.agents/skills/` and `~/.codex/skills/` at the same time to avoid duplicate entries).

For Codex plugin bundles, `.codex-plugin/plugin.json` is included at the repository root and points to `./skills`.

## License

All Rights Reserved — Copyright (c) 2026 `tiotiootio5`. See [LICENSE](LICENSE). Personal installation and use are permitted; copying, modifying, or redistributing is prohibited without prior written permission.
