---
description: Diagnose Minecraft Fabric crashes, audit mods/configs, or validate a .mrpack archive using fabcrash (read-only).
argument-hint: <auto | log-file | mods-dir | config-dir | options.txt | pack.mrpack> [--mc-version X.Y.Z]
---

Follow `skills/fabcrash/SKILL.md` strictly for the target provided in `$ARGUMENTS`:

- `auto` → **print a short token warning first** (*"Auto mode checks Fabric files automatically and can drain extra tokens in long sessions."*). Then auto-detect and run all matching read-only scripts in the current workspace (`parse_log.py` on `latest.log` / `launcher_log.txt` / newest `crash-reports/*.txt` / `hs_err_pid*.log`, `audit_mods.py` on `mods/`, `audit_configs.py` on `config/` and `options.txt`, `check_mrpack.py` on `*.mrpack` / `modrinth.index.json`) with `--json`, and keep watching for Fabric errors for the rest of the session until the user turns it off.
- Log or crash file (`latest.log`, `launcher_log.txt`, `crash-reports/*.txt`, `hs_err_pid*.log`) → run `python3 skills/fabcrash/scripts/parse_log.py <target> --json`.
- Mods folder (`mods/`) → run `python3 skills/fabcrash/scripts/audit_mods.py <target> [--mc-version <ver>] --json`.
- Config folder or file (`.json`, `.toml`, `options.txt`) → run `python3 skills/fabcrash/scripts/audit_configs.py <target> --json`.
- Modrinth archive or index (`*.mrpack`, `modrinth.index.json`) → run `python3 skills/fabcrash/scripts/check_mrpack.py <target> --json`.
- No argument given → ask the user which log, `mods/` folder, `config/` folder, or `.mrpack` file to inspect.

Keep all inspections read-only. Lead with confirmed evidence, exact file names and line numbers, and ask permission before modifying any modpack files.
