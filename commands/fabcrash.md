---
description: Diagnose Minecraft Fabric crashes, audit mods/configs, or validate a .mrpack archive using fabcrash (read-only, token-efficient).
argument-hint: <auto | off | status | log-file | mods-dir | config-dir | options.txt | pack.mrpack> [--mc-version X.Y.Z]
---

Follow `skills/fabcrash/SKILL.md` strictly for `$ARGUMENTS` (on Windows, use `py -3` or `python` instead of `python3`; resolve `<plugin>` to this plugin's install folder so scripts work from any working directory):

Every `/fabcrash` reply must start on the first line with `🧵💥 fabcrash v<version from plugin.json>` (only once per reply; no ASCII art, boxes, or image files). Never put `🧵💥` inside `--json` output, `crashes.md`, or `working.md`.

- `auto` → Turn **ON** session auto mode for the rest of the session (until `off`). Start with `🧵💥 fabcrash v<version from plugin.json>`, followed by the compact plain-text status (what will be checked + token warning). Then run **one** command: `python3 <plugin>/skills/fabcrash/scripts/triage.py . [--mc-version <ver>]` (compact JSON, auto-detects MC/Loader/Java versions from logs, capped at 4000 chars), and report confirmed evidence with line numbers. Keep monitoring Fabric-related user-provided context for the rest of the session; do not repeatedly scan or poll files unless asked.
- `off` → Turn **OFF** session auto mode. Start with `🧵💥 fabcrash v<version from plugin.json>`, followed by the compact `off` status line. Continue answering direct Fabric questions normally, without automatic scans.
- `status` → Start with `🧵💥 fabcrash v<version from plugin.json>`, followed by whether auto mode is `ON` or `OFF` and what will be done next.
- **One-shot target (1x only — does not enable `auto`):** start with `🧵💥 fabcrash v<version from plugin.json>`, then run:
  - Log or crash file (`latest.log`, `latestlog.txt`, `launcher_log.txt`, `crash-reports/*.txt`, `hs_err_pid*.log`) → `python3 <plugin>/skills/fabcrash/scripts/parse_log.py <target> --json` (drill down with `--lines START-END`).
  - Mods folder (`mods/`) → `python3 <plugin>/skills/fabcrash/scripts/audit_mods.py <target> [--mc-version <ver>] [--loader-version <ver>] [--java-version <ver>] --errors-only --json`.
  - Config folder or file (`.json`, `.toml`, `options.txt`) → `python3 <plugin>/skills/fabcrash/scripts/audit_configs.py <target> --json`.
  - MRPACK (`*.mrpack`, `modrinth.index.json`) → `python3 <plugin>/skills/fabcrash/scripts/check_mrpack.py <target> --errors-only --json`.
- No argument given → reply with `🧵💥 fabcrash v<version from plugin.json>` and briefly ask what to check (`log`, `mods/`, `config/`, or `.mrpack`). Do **not** run any script.

Keep all inspections read-only (only `ledger.py` writes `crashes.md` and `working.md`; always tell the user which file was written and in which folder) and ask permission before modifying any modpack files.
