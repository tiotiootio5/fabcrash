---
name: fabcrash
description: Diagnose Minecraft Fabric modpack crashes, audit mod conflicts/configs/.mrpack archives, and track resolved crashes with compact, token-efficient stdlib scripts.
---

# fabcrash

Read-only workflow for **Minecraft Fabric** modpacks. Never execute JARs, never minify configs, and prefer `--json` (compact single-line output). See [references/scripts.md](references/scripts.md) for all script flags.

## 1. Pick the Right Script First

- **Full auto sweep:** `python3 skills/fabcrash/scripts/triage.py [dir] [--mc-version X.Y.Z]`
- **Crash / log:** `python3 skills/fabcrash/scripts/parse_log.py <file> --json` (use `--lines START-END` to drill down instead of reading the whole file)
- **Mods folder:** `python3 skills/fabcrash/scripts/audit_mods.py <mods_dir> [--mc-version X.Y.Z] --errors-only --json`
- **Configs:** `python3 skills/fabcrash/scripts/audit_configs.py <path> --json` (`[UNSUPPORTED]` hidden by default; pass `--show-unsupported` only when needed)
- **MRPACK:** `python3 skills/fabcrash/scripts/check_mrpack.py <pack.mrpack> --errors-only --json`

## 2. Classify the Failure

1. **Dependency / Loader:** `Incompatible mods found`, `ModResolutionException`, missing dep, `breaks`/`conflicts`.
2. **API / Version Mismatch:** `NoClassDefFoundError`, `NoSuchMethodError`, `NoSuchFieldError`, `IncompatibleClassChangeError`, `AbstractMethodError`.
3. **Mixin Failure:** `MixinApplyError`, `InvalidInjectionException`, `MixinTransformerError` (identify mixin class, target class, and owning mod ID).
4. **Native GPU / Driver (`hs_err_pid*.log`):** `SIGSEGV` / `EXCEPTION_ACCESS_VIOLATION` in OpenGL/Vulkan/GLFW/OpenAL libs.
5. **Silent Exit:** truncated log without normal shutdown marker — check OOM kills, native crashes, or threaded input mods.

## 3. Safe Fix Order

- **Channel priority:** latest stable `release` over `beta`/`alpha`.
- **Fix order:** `de-conflict config` → `downgrade 1 version step` → `replace or remove`.
- Ask permission before modifying or downloading modpack files.

## 4. Crash Ledger (`crashes.md`)

When a crash is resolved, log it with the columns in [references/crash-ledger-template.md](references/crash-ledger-template.md). Check for an existing row matching `MC Version`, `Mod & Version`, and `Root Cause` before appending. In chat-only environments without disk write access, output the Markdown row in chat.

## 5. Output Style

Answer first. Stay concise and factual. Cite exact filenames, mod versions, and line numbers. Never blame the last mod in a log without stack or mixin evidence.
