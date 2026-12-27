---
description: Diagnose Minecraft Fabric crashes, audit mods/configs, or validate a .mrpack archive using fabcrash (read-only, token-efficient).
argument-hint: <auto | log-file | mods-dir | config-dir | options.txt | pack.mrpack> [--mc-version X.Y.Z]
---

Follow `skills/fabcrash/SKILL.md` strictly for `$ARGUMENTS` (on Windows, use `py -3` or `python` instead of `python3`; resolve `<plugin>` to this plugin's install folder so scripts work from any working directory):

- `auto` → **print a short token warning first** (*"Auto mode runs a full Fabric sweep and uses extra tokens in long sessions."*). Then run **one** command: `python3 <plugin>/skills/fabcrash/scripts/triage.py . [--mc-version <ver>]` (compact JSON, auto-detects MC/Loader/Java versions from logs, capped at 4000 chars), and report confirmed evidence with line numbers. Keep watching Fabric errors for the rest of the session until turned off.
- Log or crash file (`latest.log`, `latestlog.txt`, `launcher_log.txt`, `crash-reports/*.txt`, `hs_err_pid*.log`) → `python3 <plugin>/skills/fabcrash/scripts/parse_log.py <target> --json` (drill down with `--lines START-END`).
- Mods folder (`mods/`) → `python3 <plugin>/skills/fabcrash/scripts/audit_mods.py <target> [--mc-version <ver>] [--loader-version <ver>] [--java-version <ver>] --errors-only --json`.
- Config folder or file (`.json`, `.toml`, `options.txt`) → `python3 <plugin>/skills/fabcrash/scripts/audit_configs.py <target> --json`.
- MRPACK (`*.mrpack`, `modrinth.index.json`) → `python3 <plugin>/skills/fabcrash/scripts/check_mrpack.py <target> --errors-only --json`.
- No argument given → ask which target to inspect.

Keep all inspections read-only (only `ledger.py` writes `crashes.md`) and ask permission before modifying any modpack files.
