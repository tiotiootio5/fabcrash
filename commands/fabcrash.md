---
description: Diagnose Minecraft Fabric crashes, audit mods/configs, or validate a .mrpack archive using fabcrash (read-only, token-efficient).
argument-hint: <auto | log-file | mods-dir | config-dir | options.txt | pack.mrpack> [--mc-version X.Y.Z]
---

Follow `skills/fabcrash/SKILL.md` strictly for `$ARGUMENTS`:

- `auto` → **print a short token warning first** (*"Auto mode runs a full Fabric sweep and uses extra tokens in long sessions."*). Then run **one** command: `python3 skills/fabcrash/scripts/triage.py . [--mc-version <ver>]` (compact JSON, capped at 4000 chars), and report confirmed evidence with line numbers. Keep watching Fabric errors for the rest of the session until turned off.
- Log or crash file (`latest.log`, `launcher_log.txt`, `crash-reports/*.txt`, `hs_err_pid*.log`) → `python3 skills/fabcrash/scripts/parse_log.py <target> --json` (drill down with `--lines START-END`).
- Mods folder (`mods/`) → `python3 skills/fabcrash/scripts/audit_mods.py <target> [--mc-version <ver>] --errors-only --json`.
- Config folder or file (`.json`, `.toml`, `options.txt`) → `python3 skills/fabcrash/scripts/audit_configs.py <target> --json`.
- MRPACK (`*.mrpack`, `modrinth.index.json`) → `python3 skills/fabcrash/scripts/check_mrpack.py <target> --errors-only --json`.
- No argument given → ask which target to inspect.

Keep all inspections read-only and ask permission before modifying any modpack files.
