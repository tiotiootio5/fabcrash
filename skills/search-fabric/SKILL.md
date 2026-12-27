---
name: search-fabric
description: Research Minecraft Fabric crashes, compatibility, and official Modrinth/CurseForge/GitHub fixes using the host agent's native web tools without wasting tokens.
---

# search-fabric

Uses the host agent's native web search/fetch tools — no API keys or extra packages.

## Workflow

1. **Extract exact identifiers first:** MC version, Fabric Loader version, exception class + failing method/mixin target, suspected mod ID/version, or native library name (`hs_err_pid`).
2. **One focused query per crash** — prefer official sources in order:
   - Official GitHub repo (Issues, PRs, Releases, Changelogs)
   - Modrinth (`site:modrinth.com "<mod>" "<mc>" fabric`)
   - CurseForge (`site:curseforge.com "<mod>" "<mc>" fabric`)
   - Fabric docs (`site:fabricmc.net`)
3. **Token discipline:** Never dump full web pages into context. Extract the single decisive fact, exact version, and URL immediately. Skip re-searching if the snippet already answers the question.
4. **Verify before recommending:** Confirm exact MC + Fabric Loader match. Prefer stable `release` over `beta`/`alpha`. Label unverified forum tips as *unconfirmed speculation*. Recommend downloads only from Modrinth, CurseForge, or official GitHub Releases.
5. **Ask permission first** before downloading, replacing, or removing any modpack file. If no upstream fix is confirmed, state what was searched and suggest the next safe isolation step (config de-conflict or single-step downgrade).
