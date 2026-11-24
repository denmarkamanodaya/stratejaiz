# 05 · Official Rules, judging and compliance

Single source for what the hackathon rules and the policies they cite require, and how this project
meets each one. Other docs point here instead of repeating it.

**Live re-check 2026-11-24** (cloud9.devpost.com/rules, read in the owner's browser). The summary
below still matches the live page. Points relevant to an in-app AI assistant:

- **No rule bans AI features or third-party AI services.** "Third Party Integrations: If a Project
  integrates any third-party SDK, APIs and/or data, Entrant must hold all rights, licenses, consents,
  and permissions necessary…" So a model provider's terms must allow our use (data licence 4(c) adds
  the no-training / no-retention condition).
- **Judging may use "automated AI-driven analysis"** alongside judge panels.
- **Eligible tools** now name JetBrains Air as well as JetBrains IDEs and Junie. The repo may commit
  `.idea`, `.junie` or `.air` "as supporting evidence".
- **"GRID data is optional."**
- **The repo must be public, with a detectable open-source licence file.**
- **Dates:** unchanged (submission closes Jan 12, 2027 11:00 PT; judging Jan 27 – Feb 3; winners
  ~Feb 8).

Sources, read 2026-11-20:
- Devpost Official Rules (owner's saved copy of cloud9.devpost.com/rules);
- Riot developer policies: general, game-specific, and the League "Game Policy" section;
- the data repo's `LICENSE.md` and `AGENTS.md`.

## Dates (Pacific Time)

| Event | Pacific Time | Perth (AWST, UTC+8) |
|---|---|---|
| Submission period | Nov 17, 2026 11:00 – **Jan 12, 2027 11:00** | Nov 18 03:00 – **Jan 13, 2027 03:00** |
| Judging | Jan 27, 2027 15:00 – Feb 3, 2027 15:00 | Jan 28 07:00 – Feb 4 07:00 |
| Winners | ~Feb 8, 2027 12:00 | ~Feb 9 04:00 |

- **Our target:** submitted by **Jan 11, 2027 (Perth evening)**. Jan 12 is the only buffer.
- The repo, build instructions and any demo must stay free and available until **Feb 3, 2027 15:00 PT**.

## Eligibility and entry

- Individuals at the age of majority, teams or organisations; excluded regions include Brazil, Quebec, Russia, Crimea, Cuba, Iran, North Korea and other OFAC-sanctioned regions.
- Each registrant gets 1 JetBrains All Products Pack code + 1 AI Ultimate code (two months, needs an IDE licence, trial or EAP). Use them for PyCharm Pro, WebStorm, Junie and AI Assistant.
- The project must be new or significantly updated after Nov 17, 2026. Ours is new.
- All materials in English.
- Submission is our original work, solely owned. Open-source libraries are allowed if their licences are followed.

## Judging

- **Stage 1 (pass/fail):** fits the theme and reasonably applies the required JetBrains tools.
- **Stage 2:** five criteria, **equally weighted**. Ties are broken in this order.

| Criterion | What judges ask | How we answer it | Where |
|---|---|---|---|
| Technological Implementation | How thoroughly and skilfully are JetBrains tools used? A working, non-trivial implementation? | The engine (M1–M7 + planner) is non-trivial. JetBrains use is deep and visible: see "JetBrains usage plan" below | P0–P10, `docs/jetbrains-log.md` |
| Design | A complete, coherent product experience, **not a technical proof of concept** | Plain but finished Match Prep flow: draft → prep → export. Consistent tokens, empty/loading/error states. A static mock is approved by the owner before building | P8 |
| Potential Impact | A credible, specific case for a real problem and audience, shown working | Coach prep time and spreadsheet chaos (the category's own words); demo on a real C9 Kia opponent | P10 |
| Quality of the Idea | Creative, novel, different from existing tools | Chess-engine framing: opponent-habit-aware search over pro states, plus Fearless-aware drafting (`04-chess-engine.md`) | P5–P7 |
| Presentation | Video shows it working end to end; pitch says problem, audience, why it matters; easy to follow | 3-minute script: problem (15 s) → Match Prep live (2 min) → how it works (30 s) → impact (15 s) | P10 |

**Bonus (Best AI-Powered Workflow Story):** judged on how clearly and completely it shows our use of
JetBrains IDEs, Junie or JetBrains Air. Deliverable: `AI_SHOWCASE.md` at the repo root (the rules'
own example), plus an optional short video.

## Submission requirements → our deliverable

| Requirement (rules section 4) | Deliverable |
|---|---|
| Built with at least one JetBrains tool | PyCharm Pro, WebStorm, Junie, AI Assistant (plan below) |
| Public GitHub/GitLab/Bitbucket repo with all source, assets, run instructions; `.idea`/`.junie`/`.air` encouraged | Public GitHub repo (owner creates and pushes; a separate yes); `.idea/` incl. run configurations, `.junie/` |
| Open-source licence detectable in the repo's About section | `LICENSE` (MIT, detected by GitHub) |
| Text description: features, functionality, JetBrains tools used | Devpost text, drawn from `docs/jetbrains-log.md` |
| Demo link if a website, otherwise a judge-accessible build | **Hosted password-protected demo** (organisers encouraged it) + one-command local build as fallback (see "Working demo" below) |
| Video < 3 min, public on YouTube, shows the project working, **no third-party trademarks or copyrighted music without permission** | Riot assets allowed (organisers, D-44), so champion names and icons may appear. No copyrighted music (none, or our own). Riot boilerplate on the end card |
| Methodology write-up | `docs/methodology.md` |
| Bonus link | `AI_SHOWCASE.md` |

## Working demo vs the data licence

- The rules ask websites for a demo link (login credentials allowed), available until Feb 3.
- The data licence forbids uploading or mirroring the data, or derived datasets, "anywhere outside the user's machine" (`AGENTS.md`). Section 3(a) of the licence forbids giving derivatives to third parties; showing demos to judges is allowed.
- **Organiser answer (2026-11-21, relayed by the owner):** "You may host a password-protected web
  demo. This is encouraged because it will simplify judging for us." Keep a copy of that reply (link
  or screenshot) as the written permission.
- **Plan (D-42):**
  - Primary: a **hosted, password-protected demo** (one container: FastAPI serving the API + the built SPA). Credentials go only in the Devpost testing instructions, never in the repo.
  - What goes on the host: gold tables + trained models (aggregates) only. Never raw feeds, bronze or silver rows.
  - Ad-hoc uploads (`07-adhoc-ingest-and-review.md`) are processed in memory and discarded. Only
    their aggregate contributions and per-game review frames are kept. The "Load a new game" button
    uses held-out series from the provided data.
  - After the hackathon, the provided data is no longer used. The tool works only on data the user is licensed for.
  - It stays up until judging ends (Feb 3, 2027 15:00 PT); winners are announced ~Feb 8. Taken down when the hackathon ends (data licence section 6).
  - Fallback: the one-command local build (`uv run stratejaiz demo`) stays documented in the README.
  - The video still carries the demo, since judges may judge on the video alone.
  - Choosing a host and deploying are owner yeses (cost + infra), decided by P7 (D-43).

## Third-party data and Riot policies

The rules say projects using Riot titles must comply with Riot's developer policies, and that we
must hold rights to any third-party SDK, API or data.

| Topic | Policy says | Our action |
|---|---|---|
| Legal boilerplate | Required, "readily visible to players" | Exact text below in the README, the app footer and the video end card |
| Data Dragon | Listed as an asset to use in development and marketing; "can be used by third-party developers" | P3 unblocked: use Data Dragon for item stats, costs, build tree and ability text |
| Riot assets (names, champion/item icons, Data Dragon art) | Riot's policy lists Data Dragon as a usable asset. **Organisers confirmed 2026-11-21: Riot assets (League and VALORANT) are allowed** | Champion and item names and Data Dragon icons may be used in the app and the video (D-44). Logos only where they serve the product. No gameplay footage needed |
| Product registration | "All products must be registered… and audited" on the Developer Portal; League: register "regardless of whether or not your product uses official documented APIs" | Owner registers stratejaiz on the Riot Developer Portal (free; owner action) or confirms with the organisers it is not needed for the hackathon. Open item |
| Data ingestion | "Products should use supported services from Riot Games" | GRID data is provided by the hackathon sponsor; note in the methodology; part of the clarification request |
| Game integrity | Products "should not remove game decisions" but "may highlight decisions that are important and give multiple choices"; League lists "apps that dictate player decisions" as unapproved | The planner presents **ranked options with trade-offs** (best line + alternatives with ΔWP and n); the coach decides. No "you must" wording in UI or narration. Pre-game and review only, never in-game (D-11) |
| Hidden or anonymous players | Cannot de-anonymise hidden players | Pro players are public in the data; no ranked/solo-queue data |
| Monetisation, MMR calculators, betting | Restricted | None: free, no ratings ladder, no betting (also data licence 3(b)) |
| Leaguepedia | Not a Riot service; wiki content carries its own licence | **Dropped** (D-30). Role inference v2 must reach its target on its own |
| GRID API | **Not allowed** (organisers, 2026-11-21) | Provided files only (D-45) |
| Riot API | **Allowed** (organisers, 2026-11-21). Riot's policy approves "aggregate player stats (no specific players)" | Batch crawl of high-elo solo queue (phase PR). Aggregates only, no player identities, source-labelled. Development key in `.env`, never committed; no runtime calls (D-46) |

**Boilerplate (exact):**

> stratejaiz isn't endorsed by Riot Games and doesn't reflect the views or opinions of Riot Games or
> anyone officially involved in producing or managing Riot Games properties. Riot Games, and all
> associated properties are trademarks or registered trademarks of Riot Games, Inc.

## JetBrains usage plan (for Stage 1 and Technological Implementation)

Real, logged use in every phase. Every entry goes in `docs/jetbrains-log.md` (date, tool, task, result).

| Tool | Real use |
|---|---|
| PyCharm Pro | Main IDE. Committed run configurations (`build`, `train`, `eval`, `serve`, `demo`, `pytest`); debugger on ingest edge cases; profiler on the planner (< 300 ms target); Jupyter notebooks for exploration (outputs cleared, no data committed); DataFrame viewer for Polars tables |
| PyCharm HTTP Client | `api-requests/*.http` files exercising every endpoint (committed, synthetic inputs) |
| WebStorm (or PyCharm Pro web support) | SPA development, TypeScript checks |
| Junie | Scoped tasks per phase, for example: test suites for `stats/`, Pydantic models, SPA screens, the export functions. Guided by `.junie/guidelines.md`; each task logged with what Junie did and what was fixed after review |
| AI Assistant (AI Ultimate) | Code explanations, commit message drafts, refactor suggestions; logged |

Honesty: the text description and `AI_SHOWCASE.md` also name the other AI tools used (Claude Code,
Claude API for narration). The bonus story focuses on the JetBrains tools, as the rules require.
