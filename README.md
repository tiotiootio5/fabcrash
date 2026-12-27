# fabric-modpack-helper

General-purpose Minecraft Fabric modpack plugin for **Antigravity**, **Claude Code**, and **Codex**.

## What It Includes

- **Core workflows** (`skills/fabric-modpack-helper/SKILL.md` + `rules/AGENTS.md`):
  - Diagnose crashes & logs (dependency errors, API mismatches, Mixin failures, native GPU crashes, silent exits)
  - Audit mods & conflicts (`fabric.mod.json` checks, MC version compatibility, optional `intermediary` symbols, basic red flags)
  - Safe updates & downgrades (prefer stable `release`, stepwise rollback)
  - Normal pack & config hygiene (readable configs, `.mrpack` validation)
  - Crash ledger (`crashes.md` template in `references/crash-ledger-template.md`)
- **Python 3 stdlib scripts** (`skills/fabric-modpack-helper/scripts/`):
  - `audit_mods.py` — duplicate mod IDs, `breaks`/`conflicts`, optional `--intermediary <jar>`, and basic suspicious class-name scan.
  - `check_mrpack.py` — validates `.mrpack` `modrinth.index.json` (`fileSize`, `hashes.sha1`, `hashes.sha512`).
  - `parse_log.py` — extracts ERROR/FATAL, `Caused by`, `MixinApplyError`, `NoClassDefFoundError`, `NoSuchMethodError`, and tail lines.
- **Bundled research skill** (`skills/search-fabric/SKILL.md`): gathers upstream crash context from GitHub Issues, Modrinth, CurseForge, and changelogs using the host agent's built-in search tools.

## Installation

### Antigravity

```bash
mkdir -p ~/.gemini/config/plugins/fabric-modpack-helper
cp -R plugin.json rules skills ~/.gemini/config/plugins/fabric-modpack-helper/
```

### Claude Code

```bash
mkdir -p ~/.claude/skills
cp -R skills/fabric-modpack-helper ~/.claude/skills/fabric-modpack-helper
```

Or install as a plugin via the bundled marketplace manifest:

```text
/plugin marketplace add tiotiootio5/plugin
/plugin install fabric-modpack-helper@fabric-modpack-helper-marketplace
```

### Codex

```bash
mkdir -p ~/.codex/skills
cp -R skills/fabric-modpack-helper ~/.codex/skills/fabric-modpack-helper
```

## License

All Rights Reserved — Copyright (c) 2026 `tiotiootio5`. See [LICENSE](LICENSE). Personal installation and use are permitted; copying, modifying, or redistributing is prohibited without prior written permission.
