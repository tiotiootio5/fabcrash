---
name: search-fabric
description: Automatic research brain for Minecraft Fabric crashes, conflicts, and compatibility. Activates automatically whenever fabcrash investigates a crash, error, Mixin failure, dependency mismatch, hs_err_pid dump, or version question — without requiring a user command. Relentlessly searches official and community sources until a verified answer is found or all reasonable leads are exhausted.
---

# search-fabric (Auto-Research Brain)

This is **not** a manual slash command. Treat it as an automatic instinct whenever diagnosing a Fabric crash, conflict, or compatibility issue — start searching immediately without waiting for the user to ask.

Uses the host agent's native web search/fetch tools (no API keys or extra packages).

## Automatic Escalation Loop

Never stop after a single failed query. Escalate through these tiers until you find a verified root cause/fix:

1. **Extract Exact Identifiers First:**
   - MC version, Fabric Loader version, exception class + failing method/class/mixin target, suspected mod ID/version, or native library/driver name (`hs_err_pid`).
2. **Tier 1 — Official Upstream Sources:**
   - Official mod GitHub repo (open & **closed** Issues, PRs, Releases, Changelogs)
   - Modrinth (`site:modrinth.com "<mod>" "<mc>" fabric`)
   - CurseForge (`site:curseforge.com "<mod>" "<mc>" fabric`)
   - Fabric core repos/docs (`site:github.com/FabricMC`, `site:fabricmc.net`)
3. **Read the Mod's GitHub Repo & Trace the Flow:**
   - When a crash or conflict points to specific mod(s), read the official repo source (via fetch/GitHub tools, read-only — never execute it) instead of relying only on issue titles:
     - `fabric.mod.json`, `gradle.properties`, or `build.gradle` for exact MC, Fabric Loader, and dependency versions
     - The failing class, method, or `*.mixins.json` target and its call flow
     - Recent commits, PRs, or changelogs touching that class/mixin
   - For a **conflict between two mods**, compare how both mods hook the same class, mixin target, or event so you understand *why* they collide before suggesting a fix.
4. **Tier 2 — Broaden & Rephrase (if still unclear):**
   - Search the exact exception + mixin/method name without the mod name (another mod or library may own the conflict)
   - Drop line numbers, memory addresses, or patch digits to catch adjacent reports
   - Search the dependency/library repo or GPU/driver issue tracker (for `hs_err_pid` crashes)
   - Check changelogs of newer AND older versions of the suspected mod
5. **Tier 3 — Community Sources (last resort):**
   - Search developer forums, issue mirrors, Reddit, or Stack Overflow for matching stack traces
   - Always label unverified community tips as *unconfirmed speculation*

## Verification & Safety Rules

- Keep extracted answers concise — pull the decisive fact, exact version, and URL instead of dumping raw web pages.
- **Never guess or fabricate fixes.** Confirm exact MC + Fabric Loader compatibility.
- Prefer stable `release` over `beta`/`alpha`. Recommend downloads only from official Modrinth, CurseForge, or GitHub Releases pages.
- **Ask permission first** before downloading, replacing, removing, or modifying any modpack file.
- Only stop without a confirmed fix once all tiers above are exhausted; then list the exact queries tried and recommend the next safe isolation step (`de-conflict config` → `downgrade 1 version step` → `replace or remove`).
