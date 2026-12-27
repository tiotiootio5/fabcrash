---
name: search-fabric
description: Research Minecraft Fabric modpack crashes, mod compatibility, official GitHub repositories/issues, Modrinth/CurseForge releases, and changelogs using the agent's built-in web search and fetch tools. Part of the fabcrash plugin.
---

# search-fabric

Built-in research workflow for **fabcrash**. Uses the host agent's native web search, fetch, or browser tools — no API keys, external packages, or extra setup required.

## When to Use

Activate whenever diagnosing a Fabric crash/conflict or checking mod compatibility, especially for:

- `NoClassDefFoundError`, `NoSuchMethodError`, `NoSuchFieldError`, or `MixinApplyError`
- `Incompatible mods found!` / `ModResolutionException`
- Native `hs_err_pid*.log` GPU/driver crashes
- Verifying whether a mod supports an exact Minecraft version, Fabric Loader version, or dependency
- Checking release channels, changelogs, known regressions, or upstream GitHub Issues/PRs

## Research Workflow

1. **Extract Exact Identifiers First:**
   - Minecraft version and Fabric Loader version
   - Exact exception class + failing method/class/mixin target
   - Suspected mod ID(s) and exact jar version(s)
   - OS / GPU driver / native library name (for `hs_err_pid` crashes)

2. **Prioritize Official Sources (in order):**
   - **Official GitHub repository** (Issues, Pull Requests, Releases, Changelogs)
   - **Official Modrinth project page** (`site:modrinth.com "<mod name>" "<mc version>" fabric`)
   - **Official CurseForge project page** (`site:curseforge.com "<mod name>" "<mc version>" fabric`)
   - **Fabric / official mod documentation** (`site:fabricmc.net` or linked official docs)

3. **Verify Compatibility & Evidence:**
   - Confirm exact **Minecraft version** and **Fabric Loader** compatibility (never assume a fix for `1.20.1` applies to `1.21.1`).
   - Check the **release channel**: prefer stable `release` over `beta`/`alpha`; only suggest `beta`/`alpha` if no stable release exists for that MC version.
   - Read upstream issue status and changelog notes to verify whether a bug is actually fixed and in which exact version.
   - **Separate confirmed fixes from community speculation:** label unverified workarounds, forum comments, or anecdotal guesses explicitly as *unconfirmed speculation*.
   - Avoid random repost/mirror sites. Recommend downloads only from official Modrinth, CurseForge, or official GitHub Releases pages.

4. **Plan & Ask Permission Before Modifying Files:**
   - Present a concise summary with:
     - Confirmed evidence & source URLs (issue/PR numbers, changelog links)
     - Candidate safe version/file and release channel
     - Exact MC and Fabric Loader versions verified
     - Any uncertainty or unconfirmed community suggestions clearly labeled
   - **Obtain explicit user permission first** before downloading, replacing, removing, or modifying any modpack files.
   - If no confirmed upstream fix is found, report what was searched and suggest the next safe isolation step (e.g., config de-conflict or single-step rollback).
