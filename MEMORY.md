# MEMORY

Decisions (D-N) and pointers. Newest decisions at the bottom. Never renumber.

## Decisions

| # | Date | Decision | Why |
|---|---|---|---|
| D-1 | 2026-11-20 | Deadline is 2027-01-13 (superseded by D-28: Jan 12, 2027 11:00 PT) | Owner |
| D-2 | 2026-11-20 | League of Legends only (no VALORANT) | Owner choice; more Cloud9 matches (C9 Kia: 53 series) |
| D-3 | 2026-11-20 | Product: opponent scouting + game plan, counter picks, map zones, item clock, time-bound if/then plan, live recompute | Owner's questions, 2026-11-20 session |
| D-4 | 2026-11-20 | Hackathon-speed code rules, not dk-coding | Owner choice |
| D-5 | 2026-11-20 | Python 3.14 via `uv` | Built-in `compression.zstd` reads the feeds; no extra package |
| D-6 | 2026-11-20 | React 19 + Vite + TypeScript SPA, simple boxes and forms | Owner choice; engine is the priority |
| D-7 | 2026-11-20 | Polars + Parquet for the pipeline; scikit-learn for models (`HistGradientBoostingClassifier`, logistic regression); no LightGBM, DuckDB or pandas | One engine per job; sklearn's histogram GBDT is enough for ~100k rows and avoids a dependency |
| D-8 | 2026-11-20 | Claude writes wording only; all numbers come from the engine | Trust, and the judges can verify every figure |
| D-9 | 2026-11-20 | GRID API is optional (PX), behind a `MatchSource` port; local data first | Owner is checking access |
| D-10 | 2026-11-20 | Data Dragon (Riot public static data) for item stats, costs, build tree and ability text, **pending the Official Rules check** | GRID has item names only; fallback in P3 |
| D-11 | 2026-11-20 | Coaching tool (pre-game plan, scrim/review, state explorer), not a live in-game overlay | Riot's third-party policy may restrict live decision apps; to be verified before anything live |
| D-12 | 2026-11-20 | Approved dependencies: polars, numpy, scikit-learn, orjson, fastapi, uvicorn, anthropic; dev: pytest, ruff. Web: react, react-dom, vite, typescript, @vitejs/plugin-react; dev: openapi-typescript. Pin exact versions released ≥7 days earlier | Plan approval 2026-11-20 |
| D-13 | 2026-11-20 | Derived data and models live only in `var/`, never committed or published, and are not used after the hackathon | Data licence 3(a), 3(d), 6 |
| D-14 | 2026-11-20 | Counters use empirical-Bayes shrinkage and always show n; `low data` when n < 10 | Matchups are sparse (LEARNING.md) |
| D-15 | 2026-11-20 | Enter **Category 2 (LoL): Macro Scouting & Draft Management System**, covering both featured blueprints: automated Macro Scouting Tool and Modular Draft Organizer with **Fearless Draft** | Published requirements; our scouting + counter engine fits both |
| D-16 | 2026-11-20 | Draft logic assumes **hard Fearless**: a champion played by either team in an earlier game of the series is locked | Data: 569 multi-game series, 0 cross-game champion repeats by either team |
| D-17 | 2026-11-20 | JetBrains evidence: PyCharm (engine), WebStorm or PyCharm Pro (web), Junie for scoped tasks. Commit `.idea/` (minus `workspace.xml`, `shelf/`) and `.junie/`; keep `docs/jetbrains-log.md` from P0 | Requirement: at least one JetBrains tool; committing `.idea`/`.junie` is encouraged; the text must say what each tool did |
| D-18 | 2026-11-20 | Public GitHub repo at submission, `LICENSE` = MIT (**owner to confirm the licence**; creating and pushing the remote is a separate owner yes) | Requirement: public repo + open-source licence file at the root |
| D-19 | 2026-11-20 | Judge build = repo + install steps that build from the judge's own data clone. No public hosted demo unless the organisers confirm a judges-only one is allowed | Data licence 3(a): no derived data to third parties; judges already have the data |
| D-20 | 2026-11-20 | No Riot artwork (icons, splash) in the MVP; champion and item names and numbers only | Avoids asset-licence questions; the UI is plain anyway |
| D-21 | 2026-11-20 | Bonus case study centres on the eligible tools (JetBrains IDEs, Junie, JetBrains Air) and stays honest about every AI tool used, including Claude Code | Bonus eligibility list in the requirements |
| D-22 | 2026-11-20 | Official Rules page returns HTTP 403 to automated fetches; the owner provides a downloaded copy for the P0 rules check | Fetch attempt 2026-11-20 |
| D-23 | 2026-11-20 | **Chess-engine framing:** champions = pieces with profiles; evaluation = comp-aware WP model; moves = macro actions + builds; search = expectimax over the opponent's *habitual* replies (M7), depth 3 × 3 min, beam 4, n ≥ 15 pruning (`docs/04-chess-engine.md`) | Owner request; LoL is simultaneous and hidden, so plan against habits, not a perfect opponent |
| D-24 | 2026-11-20 | Factorization machine (champion embeddings), expectimax and kNN are written in numpy: no new dependency | Sparse champion pairs need pooled strength; keeps the D-12 list unchanged |
| D-25 | 2026-11-20 | **Match Prep** (our team + 5 vs their team + 5 → full report) is the main screen and main endpoint `POST /v1/match/prep` | Owner: "chosen Team ABC with these heroes → recompute best plan, moves, items, builds" |
| D-26 | 2026-11-20 | Cut order: draft win model → State Explorer → narration polish → planner depth 2. Never cut: data guard, role inference, M1/M5, Match Prep, submission items | Planner phase added; deadline fixed |
| D-27 | 2026-11-20 | Phases renumbered: new P6 Planner; API → P7, SPA → P8, Claude → P9, submission → P10 | Rev 2 plan |
| D-28 | 2026-11-20 | **Deadline = Jan 12, 2027 11:00 PT (Jan 13 03:00 AWST).** Target: submitted by Jan 11. Repo and build stay available until Feb 3, 2027 15:00 PT. Supersedes D-1's date | Official Rules section 1 and Testing |
| D-29 | 2026-11-20 | Judging = five equal criteria (Technological Implementation incl. JetBrains depth, Design, Impact, Idea, Presentation) after a pass/fail theme + JetBrains check. The UI is still engine-first but must be a **complete, coherent product**, not a proof of concept; P8 starts with a static mock for owner approval | Rules section 6 |
| D-30 | 2026-11-20 | Leaguepedia dropped | Not a Riot service; separate content licence; rules require full rights to third-party data |
| D-31 | 2026-11-20 | Data Dragon allowed (Riot policy lists it as a usable asset); P3 unblocked | Riot general policy |
| D-32 | 2026-11-20 | Riot boilerplate (exact text in `docs/05-rules-and-judging.md`) in the README, app footer and video end card | Riot general policy, required by rules section 4 |
| D-33 | 2026-11-20 | The planner offers **ranked options with trade-offs**, never a single dictated action; no "you must" wording | Riot: "may highlight decisions… give multiple choices"; "apps that dictate player decisions" unapproved |
| D-34 | 2026-11-20 | Judge build = one command (`uv run stratejaiz demo`), FastAPI serving the built SPA. Hosted demo only after a written organiser yes + owner yes | Rules want a demo link for websites; data licence forbids derived data off the user's machine |
| D-35 | 2026-11-20 | Bonus deliverable = `AI_SHOWCASE.md` at the repo root | Rules' own example |
| D-36 | 2026-11-21 | **The scrub timeline is the main Match Prep view.** 71 frames (0:00–35:00, every 30 s) computed per matchup and loaded once; scrubbing is client-side. Planner options are fetched per decision point and cached (`docs/06-scrub-timeline.md`) | Owner: "scrub to 3:00 → Player A should have these items, should not go beyond this point because the enemy does this" |
| D-37 | 2026-11-21 | The "do not go beyond" safe line = lane depth past which 60% of this champion's deaths in this phase (and matchup when n allows) happen; shown with n and phrased as evidence | Positions are event-based; honest and computable |
| D-38 | 2026-11-21 | The map is an original schematic SVG from `model/zones.py`; no Riot map art | Riot policy + D-20 |
| D-39 | 2026-11-21 | Item Clock and State Explorer screens are merged into the timeline (player cards + state overrides) | One coherent product flow (Design criterion) |
| D-40 | 2026-11-21 | **All docs approved by the owner.** P0 starts Monday 2026-11-23 | Owner review |
| D-42 | 2026-11-21 | **Hosted password-protected demo is the judges' primary access.** Organisers' written answer: "You may host a password-protected web demo. This is encouraged because it will simplify judging for us." Host holds gold tables + models only; credentials only in the Devpost testing instructions; up until Feb 3, 2027 15:00 PT; torn down after the hackathon. Supersedes D-19 and D-34 (local build stays as fallback) | Organiser reply relayed by the owner; keep a copy of it |
| D-43 | 2026-11-21 | Host for the demo: **pending, owner decides by P7 (Dec 28)**. Default recommendation: an AWS Lambda container image + Function URL (≈ $0 at judging traffic, the owner's existing AWS skills). Alternative: one small always-on container host (no cold start, a few dollars a month). Each deploy and account change is an owner yes | Cost-minimal rule; deploy needs approval |
| D-44 | 2026-11-21 | **Riot assets are allowed** (League and VALORANT): champion and item names and Data Dragon icons in the app and the video. Supersedes D-20. The map stays the approved schematic; icons may go inside the approved layout | Organiser answer to question 2, relayed by the owner |
| D-45 | 2026-11-21 | **GRID API not allowed**; only the provided data files. PX removed. Supersedes D-9 | Organiser answer, relayed by the owner |
| D-46 | 2026-11-21 | **Riot API allowed** → phase PR: batch crawl of high-elo KR + NA solo queue (match-v5 + timelines) as labelled priors and backfill (roles, skill order, runes, spells, per-minute frames, matchup priors). Aggregates only; no player identities; no runtime API calls | Organiser answer; fills GRID's gaps |
| D-47 | 2026-11-21 | Licence **MIT** confirmed (closes D-18) | Owner |
| D-48 | 2026-11-21 | Demo host = **AWS** (closes D-43). Default: Lambda container image + Function URL. Account and region confirmed at P7; each apply is an owner yes | Owner |
| D-49 | 2026-11-21 | JetBrains: PyCharm Pro + JetBrains Air activated. Junie wanted (owner to activate); WebStorm not needed (PyCharm Pro covers the web stack) | Owner; eligible-tools list |
| D-50 | 2026-11-21 | Junie activated. The owner has a Riot developer account and an API key (provided on request when the PR crawler is ready). Question 3 (portal registration) is closed by the owner: no further action | Owner |
| D-51 | 2026-11-21 | **No offline mode and no desktop/DMG build.** Judges must be able to run the app, so it is online (hosted demo); the local `stratejaiz demo` stays as a fallback only | Owner rejected the DMG plan |
| D-52 | 2026-11-21 | **Ad-hoc ingest inside the hosted app**: upload one LoL series (≤ 6 MB) or "Load a new game" (held-out series) → updated scouting, Fearless locks and Match Prep in < 60 s; idempotent by `seriesId` + hash; partial series supported (between games) | Owner: analysis after each game |
| D-53 | 2026-11-21 | Gold tables are **mergeable sufficient statistics**; the host holds aggregates only; raw uploads are processed in memory and discarded; S3 versioned snapshots, single writer | Data licence + organiser permission scope |
| D-54 | 2026-11-21 | **Post-game review** = Review mode of the scrub timeline (WP curve, turning points/WPA, plan vs actual, ahead/behind, safe-line breaches, next-game Fearless) | Owner ask; Impact criterion |
| D-55 | 2026-11-21 | Models are never retrained on the host; champion–challenger refresh runs locally (`var/models/registry.json`) and is redeployed | Safety + cost |
| D-56 | 2026-11-21 | **Turnaround is the purpose of upload**: after a loss, diagnose → learn → prescribe a revised plan for the next game against the same opponent, applied to Match Prep with a plan diff (`docs/08-turnaround.md`) | Owner: "game ended in a defeat → upload → … turned into a win" |
| D-57 | 2026-11-21 | "Train after a game" = **Bayesian updating with partial pooling** (Dirichlet/Beta; game weight 3 same series / 2 same patch / 1), instant on the host. Heavy model refresh stays local, champion–challenger (D-55) | One game cannot retrain a model without overfitting |
| D-58 | 2026-11-21 | Counterfactual decisions use a **doubly robust off-policy estimator** (M1 after M6 as the outcome model, M7 propensities) with an overlap guard (π ≥ 0.05, n ≥ 15, weights clipped at 20); regret = best supported option − taken action | State of the art for observational decision evaluation; less biased than kNN means |
| D-59 | 2026-11-21 | **"Us" dossier + loss signatures**: our own tendencies and recurring loss causes (Beta intervals) feed the planner as constraints | Turning a loss into a win needs our patterns, not only theirs |
| D-60 | 2026-11-23 | Build backend = `uv_build` (needed for the `stratejaiz` console script and the `engine/src` layout). Build-time only, from the uv project; outside the D-12 list, **approved by the owner 2026-11-23** | Owner |
| D-61 | 2026-11-23 | The 7-day release-age rule is enforced by `[tool.uv] exclude-newer` in `pyproject.toml`; move the date forward deliberately when upgrading | P0; D-12 |
| D-62 | 2026-11-23 | `.env` is loaded with `uv run --env-file .env`, not a dotenv library; `config.py` reads `os.environ` only | Keeps D-12 unchanged |
| D-63 | 2026-11-23 | Bronze `player_snapshots` sample the merged full state at most once per 10 s of game clock; silver resamples to the 30 s grid | P1: GRID sends full state on ~2% of events |
| D-64 | 2026-11-23 | Undone purchases are kept in bronze with `reverted = true` (both the purchase and the undo); silver drops them. Match by `revertedEventId`, fallback latest same player + item | Lossless bronze; every undo in the corpus matched by id |
| D-65 | 2026-11-23 | Games whose `played` players per team are not 5 and 5 are excluded from silver, listed in the build report. Today: one game (series 2782482) with 4 players under the wrong team. **Confirmed by the owner 2026-11-23** | Data error in GRID; one game of 1,739 |
| D-66 | 2026-11-23 | Role inference runs 3 prior re-estimation rounds, not 2: main-role share 98.6% after 2, 99.1% after 3, flat after (99.2% at 6) | P2 measurement |
| D-67 | 2026-11-23 | Plate counts are not comparable across seasons: patch 16 put plates on all three turret tiers (≤ 45 per team) vs outer turrets only in patch 15 (≤ 15). Stats and models normalise plates per season or use them within a season | P2 data |
| D-68 | 2026-11-23 | `role_conf` is the margin of the team-game's best assignment over the second best (same value for the 5 players); conf < 2 for 1.8% of rows | P2 |
| D-69 | 2026-11-23 | Icons are cached for the newest game patch in use only (16.17.1: 363 files), not per patch; icons rarely change and the UI shows one set | P3; keeps var/ small |
| D-70 | 2026-11-23 | **Accepted by the owner 2026-11-23.** Offline fallback for Data Dragon = the write-once cache in `var/ddragon/`; the money-drop cost table and hand class list (P3 task 6) are not built. Bronze has no pre-purchase money, so the fallback would need a bronze change for a case the cache already covers | P3 |
| D-71 | 2026-11-23 | Champion damage type = Data Dragon attack vs magic rating (equal = mixed); approximate, labelled as such where shown | GRID has no damage split |
| D-72 | 2026-11-23 | Shrinkage prior strength K = 10 games for every beta-binomial rate (matchups toward my champion's role WR; baseline toward 50%; item lift toward the matchup WR); 80% intervals from the Beta posterior (normal approximation) | P4; D-14 |
| D-73 | 2026-11-23 | **Accepted by the owner 2026-11-23.** Silver also excludes games under 10 minutes (remakes) and games where a monster dies before it can spawn (dragon 5:00, grubs 6:00, scuttle 3:00, Herald 15:00, Baron 20:00): their clock is unreliable. Today: 3 games (+1 under D-65) | P4 spot checks found Baron at 3:13 and grubs at 4:33 |
| D-74 | 2026-11-23 | **Accepted by the owner 2026-11-23.** Champion, meta and matchup tables weight patches from the newest patch in the data (16.17). Team and player habit tables weight from that team's/player's own newest patch, otherwise teams that last played in 2025 get n_eff ≈ 0. The phase doc's "last 10 games count double" is not built yet: it needs per-game contributions, which arrive with ad-hoc ingest (PA) | P4 |
| D-75 | 2026-11-23 | Jungle paths and jungler whereabouts come from the jungler's event positions (level-ups, abilities, kills; base excluded), shown as "where the jungler was seen". GRID logs no ordinary camps | P4 data |
| D-41 | 2026-11-21 | The Match Prep mock (`docs/design/match-prep-mock.html`) is the approved design: the shipped interface must match it exactly, with real data replacing the synthetic numbers | Owner: "I wanted the same exact interface once implemented" |

## Pointers

- Data repo: `../stl-hackathon-2026-grid-starter` (cloud9esports/stl-hackathon-2026-grid-starter @ `496fa7f`). Read its `AGENTS.md`, `README.md`, `LICENSE.md`.
- Plan source: `~/.claude/plans/this-is-perfect-now-humming-sifakis.md` (approved 2026-11-20).
- Exploration scripts from the 2026-11-20 session (temporary scratchpad, may be gone): `meta_lol.py`, `sample_feeds.py`, `timings.py`, `items.py`.
- Previous edition (Dec 2025 – Mar 2026) categories: Assistant Coach, Scouting Report Generator, AI Drafting Assistant, event minigame; bonus prizes for video, Junie/JetBrains feedback and blog. Confirm this edition's categories in P0.
