---
name: search-fabric
description: Research Minecraft Fabric modpack crashes, mod compatibility, GitHub Issues, Modrinth/CurseForge releases, and changelogs using the agent's built-in web search and fetch tools. Part of the fabric-modpack-helper plugin.
---

# search-fabric

Built-in research workflow for **fabric-modpack-helper**. Uses the host agent's native web search, fetch, or browser tools — no API keys, external packages, or extra setup required.

## When to Use

Activate whenever diagnosing a Fabric crash/conflict or checking mod compatibility, especially for:

- `NoClassDefFoundError`, `NoSuchMethodError`, `NoSuchFieldError`, or `MixinApplyError`
- `Incompatible mods found!` / `ModResolutionException`
- Native `hs_err_pid*.log` GPU/driver crashes
- Verifying whether a mod supports a target Minecraft version, Fabric Loader version, or another mod
- Checking changelogs, known regressions, or open/closed GitHub Issues

## Research Workflow

1. **Extract Exact Identifiers from Logs / Mods:**
   - Minecraft version and Fabric Loader version
   - Exact error class + failing method/class/mixin name
   - Suspected mod ID(s) and jar version(s)
   - OS / GPU driver / library name (for native crashes)

2. **Search High-Signal Sources First:**
   Run targeted queries using the agent's web search tool across:
   - **GitHub Issues / PRs:** `"<exact error or mixin>" "<mod name>" fabric`
   - **Modrinth:** `site:modrinth.com "<mod name>" "<mc version>" fabric`
   - **CurseForge:** `site:curseforge.com "<mod name>" "<mc version>" fabric`
   - **Fabric / Minecraft Docs & Wiki:** `site:fabricmc.net` or official mod documentation

3. **Verify Safe Sources & Compatibility:**
   - Confirm the target fix matches the user's **exact MC version** and **Fabric Loader** version.
   - Only recommend files from official, safe sources (**Modrinth**, **CurseForge**, or official **GitHub Releases**). Avoid random mirror/repost sites.
   - Prefer the latest stable `release` over `beta`/`alpha` when recommending updates.
   - For native crashes (`hs_err_pid`), check driver version notes, Vulkan/OpenGL flags, or known upstream bug reports.
   - Do **not** guess fixes from unrelated MC versions or unverified forum threads.

4. **Plan & Ask Before Changing Files:**
   - Present a short summary plan: confirmed root cause, candidate safe file/version, exact source URLs, issue numbers, and MC/mod versions checked.
   - **Ask the user for permission first** before downloading, replacing, removing, or modifying any file.
   - If no confirmed upstream fix is found, clearly state what was searched and suggest the next isolation step (e.g. binary search / single-version rollback).
