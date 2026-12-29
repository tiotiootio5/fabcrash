---
name: fabcrash
description: Diagnose Minecraft Fabric modpack crashes, audit mod conflicts/configs/.mrpack archives, and track resolved crashes with compact, token-efficient stdlib scripts.
---

# fabcrash

Read-only workflow for **Minecraft Fabric** modpacks across **Windows, Linux, macOS, and Android launcher folders (e.g., PojavLauncher)**. Never execute JARs, never minify configs, and prefer `--json` (compact single-line output). Only `ledger.py` may write files (`crashes.md` and `working.md`).

On **Windows**, use `py -3` or `python` instead of `python3`. On **Android**, Python requires an environment such as **Termux**; launcher data folders (e.g., PojavLauncher, Zalith Launcher) do not include Python. If Python is not available, read only the relevant parts of the log manually (errors, `Caused by:`, `Incompatible mods found!`, `MixinApplyError`, tail lines) and explicitly tell the user that the scripts were not run. Invoke scripts by path relative to this plugin folder so they work from any working directory. See [references/scripts.md](references/scripts.md) for flags and verified launcher paths.

## 1. Pick the Right Script First

- **Full auto sweep:** `python3 <plugin>/skills/fabcrash/scripts/triage.py [dir] [--mc-version X.Y.Z] [--loader-version X.Y.Z] [--java-version N]` (auto-detects MC, Loader, and Java versions from logs; checks `.minecraft/`, `minecraft/`, and PojavLauncher `latestlog.txt`)
- **Crash / log:** `python3 <plugin>/skills/fabcrash/scripts/parse_log.py <file> --json` (use `--lines START-END` to drill down instead of reading the whole file)
- **Mods folder:** `python3 <plugin>/skills/fabcrash/scripts/audit_mods.py <mods_dir> [--mc-version X.Y.Z] [--loader-version X.Y.Z] [--java-version N] --errors-only --json`
- **Configs:** `python3 <plugin>/skills/fabcrash/scripts/audit_configs.py <path> --json` (`[UNSUPPORTED]` hidden by default; pass `--show-unsupported` only when needed)
- **MRPACK:** `python3 <plugin>/skills/fabcrash/scripts/check_mrpack.py <pack.mrpack> --errors-only --json`
- **Save to ledger:** `python3 <plugin>/skills/fabcrash/scripts/ledger.py [crashes.md|working.md] --mc-version ... --loader ... --mod ... --scope Universal|Hardware --root-cause ... --fix ... --evidence ...`

## 2. Classify the Failure

1. **Dependency / Loader:** `Incompatible mods found`, `ModResolutionException`, missing dep, `breaks`/`conflicts`.
2. **API / Version / Java Mismatch:** `NoClassDefFoundError`, `NoSuchMethodError`, `NoSuchFieldError`, `ClassNotFoundException`, `UnsupportedClassVersionError`, `IncompatibleClassChangeError`, `AbstractMethodError`.
3. **Mixin Failure:** `MixinApplyError`, `InvalidInjectionException`, `InvalidMixinException`, `MixinTransformerError`, `Mixin apply ... failed` (identify mixin class, target class, and owning mod ID).
4. **Native GPU / Driver (`hs_err_pid*.log`):** `SIGSEGV` / `EXCEPTION_ACCESS_VIOLATION` in OpenGL/Vulkan/GLFW/OpenAL libs (with crash context, not normal startup info lines).
5. **Silent Exit:** truncated log without normal shutdown marker — check OOM kills, native crashes, or threaded input mods.

Whenever a crash, conflict, or version issue is found, **automatically activate `search-fabcrash`** (`skills/search-fabcrash/SKILL.md`) to search official/community sources and read the mod's GitHub repo flow (mixins, target classes, deps, recent commits) within its search budget — do **not** wait for the user to invoke a search command.

## 3. Safe Fix Order

- **Channel priority:** latest stable `release` over `beta`/`alpha`.
- **Fix order:** `install missing dependency` → `de-conflict config` → `update mod (latest stable release)` → `downgrade 1 version step` → `replace or remove`.
- **Config-fixable conflicts (two paths):**
  1. If the user provides the config file/folder, inspect it and give the exact targeted edit.
  2. If the user does not provide the config, check the Minecraft game folder (`config/` or `options.txt`) first if accessible; if not found there either, use the best available source via `search-fabcrash` (official repo/docs/wiki) to suggest the default path, key, and safe value — explicitly warning that it is unverified against their local file and may be inaccurate.
  - Always save/suggest config edits as **UTF-8 without BOM**, valid human-readable syntax (never minified), and re-check with `audit_configs.py` if an error occurs after editing.
- Ask permission before modifying or downloading modpack files.

## 4. Crash & Working Ledgers (`crashes.md` & `working.md`)

**Automatically save using `scripts/ledger.py` without asking the user first** (it only appends to the target ledger file, enforces the columns in [references/crash-ledger-template.md](references/crash-ledger-template.md), and rejects duplicates). **After writing, always tell the user which file was written (`crashes.md` or `working.md`) and in which folder.**

- **`crashes.md` (default — crashes & conflicts):**
  - **Resolved crash:** record the exact root cause, fix, and log/line evidence.
  - **Conflict fixed via config:** record the conflicting mod(s) & version(s), the conflict in `Root Cause`, the exact config file/key/value change in `Fix`, and log/config evidence.
- **`working.md` (separate — verified working mods):**
  - Pass `working.md` as the target file (`scripts/ledger.py working.md ...`).
  - Record verified non-crashing or compatible mod versions with `--root-cause "OK / No crash"` (or `"OK / Compatible with <other-mod> <ver>"`), `--fix "Keep version (verified working)"`, and exact evidence (e.g., `latest.log` normal exit or audit output).

In chat-only environments without disk write access, output the Markdown row in chat instead.

## 5. Output Style

### Compact session status

Every time `/fabcrash` is used (including `auto`, `off`, `status`, one-shot targets, and no-argument calls), start the **first line** of the reply with:

```text
🧵💥 fabcrash v1.3.2
```

Read the installed plugin version from `plugin.json`; do not guess or claim it is the latest without checking an official release source. Show `🧵💥` **only once per reply** (no ASCII art, boxes, tables, or image files). Never put `🧵💥` inside `--json` output, `crashes.md`, or `working.md`.

For `/fabcrash auto`, `/fabcrash off`, or `/fabcrash status`, follow that first line with a short plain-text status:

```text
🧵💥 fabcrash v1.3.2
✔️ auto ON — <short note of what will be checked now, e.g. scanning logs, mods/, config/, .mrpack>
⚠️ Auto mode uses extra tokens in this chat
```

For `/fabcrash off` or `/fabcrash status`, keep the same plain-text layout (e.g. `off` or `ON`/`OFF` + short next step). If `/fabcrash` is called with **no file or argument**, show only `🧵💥 fabcrash v<version from plugin.json>` and briefly ask what to check (`log`, `mods/`, `config/`, or `.mrpack`) — do **not** run any script. Running `/fabcrash <target>` (such as a log file, `mods/`, `config/`, or `.mrpack`) is **one-shot (1x only)** and does **not** turn on `auto` mode.

Keep auto mode active for the rest of the current session, until the user says `/fabcrash off`. `/fabcrash status` reports the current state. This is a session-only opt-in; never change `rules/AGENTS.md` to `alwaysApply: true` and never imply monitoring continues in future sessions. Do not poll or repeatedly scan local files: inspect only when the user provides or requests a target.

Use the user's language for the short status text. Apply status markers to the actual outcome: `✔️` completed/success, `⚠️` warning or unverified finding, `❌` failed/not completed, and `ℹ️` neutral information. Never mark a skipped, partial, or failed action as successful.

Show the installed plugin version in the activation and status output. If an official source confirms a newer release, announce both installed and latest versions and the verified release URL; otherwise say only which version is installed. Do not make background network requests just to check for updates.

Answer first. Stay concise and factual. Cite exact filenames, mod versions, and line numbers. Never blame the last mod in a log without stack or mixin evidence.
