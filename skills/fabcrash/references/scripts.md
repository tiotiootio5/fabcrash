# fabcrash Script Reference

All scripts use **Python 3 stdlib only**, are read-only, never execute JARs, and emit compact single-line JSON with `--json`.

## `parse_log.py`
```bash
python3 skills/fabcrash/scripts/parse_log.py <log_file> [--tail 10] [--max-hits 25] [--context 1] [--max-chars 4000] [--lines START-END] [--json]
```
- Stream-parses `latest.log`, `launcher_log.txt`, `crash-reports/*.txt`, and `hs_err_pid*.log`.
- Detects dependency errors, mixin failures, API mismatches, OpenGL/Vulkan native driver crashes (`nvoglv64`/`32`, `atio6axx`, `igxelpicd64`, `igvk64`, `amdvlk64`/`32`, `vulkan-1.dll`, `vkCreateDevice`, `libGL`, `libvulkan`, `libglfw`, `libopenal`), OOM, and silent exits.
- Use `--lines START-END` to drill down into a specific range instead of reading the whole file.

## `audit_mods.py`
```bash
python3 skills/fabcrash/scripts/audit_mods.py <mods_dir> [--mc-version X.Y.Z] [--intermediary <jar>] [--strict] [--errors-only] [--max-items 30] [--json]
```
- Checks duplicate mod IDs, `provides`, nested `META-INF/jars/`, `depends`/`breaks`/`conflicts`, `--mc-version`, optional `--intermediary` heuristic, and lightweight class-name indicators (`[INDICATOR:HIGH/LOW]`).

## `audit_configs.py`
```bash
python3 skills/fabcrash/scripts/audit_configs.py <path> [...] [--strict] [--show-unsupported] [--json]
```
- Validates `.json`, `.toml` (Python 3.11+ `tomllib`), `options.txt` (`key:value` syntax & duplicate keys), UTF-8/BOM, and empty/corrupted files.
- Unsupported formats (`.json5`, `.cfg`, `.yaml`, etc.) are counted in `unsupported_count` and hidden by default to save tokens.

## `check_mrpack.py`
```bash
python3 skills/fabcrash/scripts/check_mrpack.py <pack.mrpack|modrinth.index.json> [--strict] [--errors-only] [--max-items 30] [--json]
```
- Validates MRPACK v1 structure, zip-slip safety, CRC integrity, duplicate paths, `fileSize`, `hashes.sha1`/`sha512`, URLs, and optional `env`.

## `triage.py`
```bash
python3 skills/fabcrash/scripts/triage.py [workspace_dir] [--mc-version X.Y.Z] [--max-chars 4000]
```
- One-shot auto runner for `/fabcrash auto`. Detects logs (`latest.log`, `launcher_log.txt`, newest `crash-reports/*.txt`, newest `hs_err_pid*.log`), `mods/`, `config/`, `options.txt`, and `*.mrpack`/`modrinth.index.json`, runs matching checks in one call, and returns a single compact JSON summary within `--max-chars`.
