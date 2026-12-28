# fabcrash Script Reference

All scripts use **Python 3 stdlib only**, never execute JARs, and emit compact single-line JSON with `--json`. Only `ledger.py` writes files (target `crashes.md` or `working.md`).

On **Windows**, run with `py -3` or `python` instead of `python3`. All scripts work from any working directory when invoked by path (e.g., `python3 <plugin>/skills/fabcrash/scripts/triage.py <target>`).

## `parse_log.py`
```text
python3 skills/fabcrash/scripts/parse_log.py <log_file> [--tail 10] [--max-hits 25] [--context 1] [--max-chars 4000] [--lines START-END] [--json]
```
- Stream-parses `latest.log`, `latestlog.txt` (PojavLauncher), `launcher_log.txt`, `crash-reports/*.txt`, and `hs_err_pid*.log`.
- Prioritizes high-signal crash lines (`DEPENDENCY_ERROR`, `MIXIN_FAILURE`, `API_MISMATCH`, `NATIVE_JVM_CRASH`, `OUT_OF_MEMORY`, `Caused by:`) over ordinary `ERROR` lines under both `--max-hits` and `--max-chars`.
- Use `--lines START-END` to drill down into an exact line range.

## `audit_mods.py`
```text
python3 skills/fabcrash/scripts/audit_mods.py <mods_dir> [--mc-version X.Y.Z] [--loader-version X.Y.Z] [--java-version N] [--intermediary <jar>] [--strict] [--errors-only] [--max-items 30] [--json]
```
- Checks duplicate mod IDs, `provides`, recursive nested `META-INF/jars/` (max depth 4), `depends`/`breaks`/`conflicts` (including `minecraft`, `fabricloader`, and `java`), optional `--intermediary` heuristic, and lightweight class-name indicators.
- Reports corrupted (`zlib.error`) or encrypted JARs as `[ERROR]` and continues auditing remaining mods.
- `--errors-only` omits `[INFO]`, warnings, indicators, and intermediary heuristic lines.

## `audit_configs.py`
```text
python3 skills/fabcrash/scripts/audit_configs.py <path> [...] [--strict] [--show-unsupported] [--json]
```
- Validates `.json` (reports JSON with `//` or `/* */` comments as `[WARNING]` if valid after stripping comments), `.toml` (Python 3.11+ `tomllib`), `options.txt`, UTF-8/BOM, and empty/corrupted files.
- Unsupported formats (`.json5`, `.cfg`, `.yaml`, etc.) are counted in `unsupported_count` and hidden by default.

## `check_mrpack.py`
```text
python3 skills/fabcrash/scripts/check_mrpack.py <pack.mrpack|modrinth.index.json> [--strict] [--errors-only] [--max-items 30] [--json]
```
- Validates MRPACK v1 structure, zip-slip safety, CRC integrity, duplicate paths, `fileSize`, `hashes.sha1`/`sha512`, URLs (warns on hosts outside `cdn.modrinth.com`, `github.com`, `raw.githubusercontent.com`, `gitlab.com`), and optional `env`.

## `ledger.py`
```text
python3 skills/fabcrash/scripts/ledger.py [crashes.md|working.md] --mc-version X.Y.Z --loader X.Y.Z --mod "id ver" --scope Universal|Hardware --root-cause "..." --fix "..." --evidence "file:L12" [--json]
```
- Appends a new row to `crashes.md` (resolved crashes/conflicts) or `working.md` (verified working/compatible mods, with its own header) without rewriting existing content, and rejects duplicates matching normalized `(MC Version, Mod & Version, Root Cause)`.

## `triage.py`
```text
python3 skills/fabcrash/scripts/triage.py [workspace_dir] [--mc-version X.Y.Z] [--loader-version X.Y.Z] [--java-version N] [--max-chars 4000]
```
- One-shot read-only runner for `/fabcrash auto`. Detects logs (`latest.log`, `latestlog.txt`, `launcher_log.txt`, newest `crash-reports/*.txt`, newest `hs_err_pid*.log`), auto-extracts Minecraft, Fabric Loader, and Java versions from log headers, and audits `mods/`, `config/`, `options.txt`, and `*.mrpack`/`modrinth.index.json` inside the target folder or its `.minecraft/` / `minecraft/` subdirectory.
- Progressively trims `tail`, `warnings`, low-priority log lines, `mods.messages`, `configs.errors`, and `mrpack[].errors` to stay compact within `--max-chars`.

## `reach.py`
```text
python3 skills/fabcrash/scripts/reach.py modrinth search "<query>" [--mc X.Y.Z] [--loader fabric] [--limit 5]
python3 skills/fabcrash/scripts/reach.py modrinth versions <slug> [--mc X.Y.Z] [--loader fabric] [--channel release|beta|alpha] [--limit 5]
python3 skills/fabcrash/scripts/reach.py github issues <owner/repo> "<query>" [--state all|open|closed] [--limit 5]
python3 skills/fabcrash/scripts/reach.py github read <owner/repo> <path> [--ref <branch>]
python3 skills/fabcrash/scripts/reach.py doctor
```
- Optional read-only HTTP `GET` lookup CLI inspired by Agent-Reach (uniform ASCII-safe JSON envelope: `{schema_version, ok, channel, action, backend, items, meta, error}`, `meta.untrusted: true`).
- `github issues` runs separate `is:issue` and `is:pull-request` queries, merges and sorts by `updated_at` descending, slices to `--limit`, and keeps partial results in `items` while reporting any failed qualifier in `meta.partial_errors`.
- `github read` omits `--ref` by default and resolves the repository's `default_branch` via `api.github.com/repos/<owner>/<repo>`.
- HTTP `422` maps to `INVALID_QUERY`, `403`/`429` to `RATE_LIMITED` (preserving GitHub's original message). When Modrinth or GitHub cannot be reached, output includes a `fallback` hint to use the host agent's native web search/fetch tools.
- Stdlib only, zero API keys, zero cookies/browser access, allowlisted HTTPS hosts only (`api.modrinth.com`, `api.github.com`, `raw.githubusercontent.com`), 10s timeout, 1 MiB response cap, `--max-chars 4000` default.
- **Platform notes:** On Windows, replace `python3` with `py -3` or `python`. On Android, running Python requires an environment such as **Termux**; launcher folders (e.g., PojavLauncher, Zalith Launcher) do not by themselves include Python.

## Verified Official Launcher Paths

- **Vanilla Minecraft Launcher:**
  - Windows: `%APPDATA%\.minecraft`
  - Linux: `~/.minecraft`
  - macOS: `~/Library/Application Support/minecraft`
- **Prism Launcher** ([official docs](https://prismlauncher.org/wiki/getting-started/data-location/)):
  - Windows: `%APPDATA%\PrismLauncher` (instances in `instances\<name>\minecraft`)
  - Linux: `~/.local/share/PrismLauncher` (Flatpak: `~/.var/app/org.prismlauncher.PrismLauncher/data/PrismLauncher`)
  - macOS: `~/Library/Application Support/PrismLauncher`
- **Modrinth App** ([official docs](https://support.modrinth.com/en/articles/8797641-modrinth-app-storage-folder-location)):
  - Windows: `%APPDATA%\ModrinthApp\profiles\<name>`
  - Linux: `$XDG_DATA_HOME/ModrinthApp/profiles/<name>` (default `~/.local/share/ModrinthApp/profiles/<name>`)
  - macOS: `~/Library/Application Support/ModrinthApp/profiles/<name>`
- **PojavLauncher (Android)** ([official repo](https://github.com/PojavLauncherTeam/PojavLauncher/issues/2406)):
  - Android 10+: `/storage/emulated/0/Android/data/net.kdt.pojavlaunch/files/` (log: `latestlog.txt`, game: `.minecraft/`)
  - Android 9 and below: `/storage/emulated/0/games/PojavLauncher/` (log: `latestlog.txt`, game: `.minecraft/`)
- **Zalith Launcher (Android):**
  - Android 10+: `/storage/emulated/0/Android/data/com.movtery.zalithlauncher.v2/files/.minecraft`
