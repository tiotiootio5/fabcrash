---
alwaysApply: false
---

# fabcrash Rule

Activate and follow `skills/fabcrash/SKILL.md` (with `skills/search-fabcrash/SKILL.md` running automatically as the research brain whenever crashes, conflicts, or compatibility issues need external info — no separate command needed) whenever working on Minecraft Fabric modpacks, including:

- `mods/`, `config/`, `options.txt`
- `latest.log`, `latestlog.txt`, `launcher_log.txt`, `crash-reports/`, `hs_err_pid*.log`
- `.mrpack` archives, `modrinth.index.json`, or Packwiz (`pack.toml`, `index.toml`, `*.pw.toml`) files
- `crashes.md` / `working.md` ledgers or Fabric mod update/compatibility tasks

Default is `alwaysApply: false` to avoid draining tokens in unrelated chats. Users can run `/fabcrash auto` to enable auto-diagnosis mode for the current session (warn first that it uses extra tokens).
