# STATUS

Last updated: 2026-12-27. Deadline: **Jan 12, 2027 11:00 PT** (Jan 13 03:00 AWST). Target: submitted
by **Jan 11**. Rules summary: [`docs/05-rules-and-judging.md`](docs/05-rules-and-judging.md).

## Phases

| # | Phase | Target dates | Status | Doc |
|---|---|---|---|---|
| P0 | Foundations | Mon Nov 23 | Done (commit `804520c`), except owner items below | [phase-0](docs/phases/phase-0-foundations.md) |
| P1 | Ingest → bronze | Nov 24–28 | Done 2026-11-23 (commit `ad26840`), except task 5 (Riot crawler, PR) | [phase-1](docs/phases/phase-1-ingest.md) |
| P2 | Silver tables + role inference | Nov 29–Dec 4 | Done 2026-11-23 (commit `f3ce82f`), except the owner's 20-game hand check | [phase-2](docs/phases/phase-2-silver-roles.md) |
| P3 | Static data (Data Dragon) | Dec 1–3 (parallel) | Done 2026-11-23 (commit `7180192`) | [phase-3](docs/phases/phase-3-static-data.md) |
| P4 | Stats + champion profiles + opponent intelligence | Dec 5–11 | Done 2026-11-23 (commit `a024196`, pushed) | [phase-4](docs/phases/phase-4-stats.md) |
| P5 | Training (the brain: M1–M5, M7) | Dec 12–20 | Done 2026-11-23 (commit `1cefa35`, pushed); M1 at 3.1% accepted (D-76) | [phase-5](docs/phases/phase-5-training.md) |
| P6 | Planner (chess-engine search) | Dec 21–27 | Done 2026-11-23 (commit `0e687e9`, pushed) | [phase-6](docs/phases/phase-6-planner.md) |
| P7 | Advice engine + API (Match Prep) | Dec 28–Jan 1 | Built 2026-11-23; first deploy waits for the owner | [phase-7](docs/phases/phase-7-advice-api.md) |
| P8 | SPA (complete product flow) | Jan 2–5 (mock **approved 2026-11-21**) | Done 2026-11-23 (local + Docker image e2e 20/20, Chrome click-through); visual redesign moves to PU | [phase-8](docs/phases/phase-8-spa.md) |
| P9 | Claude game plan | Jan 6–7 | Planned | [phase-9](docs/phases/phase-9-claude-plan.md) |
| P10 | Eval, demo, submission | Jan 8–11 (Jan 12 buffer; closes 11:00 PT) | Planned | [phase-10](docs/phases/phase-10-eval-submit.md) |
| PA | Ad-hoc ingest + review + **Turnaround** (lost game → revised plan; hosted app; parallel teammate) | Dec 30–Jan 5 | Planned | [phase-a](docs/phases/phase-a-adhoc-review.md) |
| PR | Riot API enrichment (high-elo solo queue: roles, skill order, runes, per-minute frames, priors) | Crawler Nov 28; overnight crawls Nov 28–Dec 6; mapped in P2 | Planned | [phase-r](docs/phases/phase-r-riot-api.md) |
| PU | Coach Board UI redesign (U1–U6; UI only, mock approved 2026-11-23, D-97) | Jan 2–7 (parallel with P9) | Planned | [phase-u](docs/phases/phase-u-ui-redesign.md) |
| PQ | Ask stratejaiz, engine mode (no API key): drawer + voice, 17 intents, digit-free templates | Nov 24 | Done 2026-11-24. Held-back phrasing accuracy 95% (set 3; target 90%) | [phase-q](docs/phases/phase-q-ask-engine.md) |

## Next step

**Next (2026-11-23, owner):** further owner-led refinements (the owner plans to revisit the score computation), then PA (Turnaround). AWS deploy waits on the owner's profile and `.env` secrets; JetBrains evidence still needs real Junie / AI Assistant tasks (D-99). Work through D-118 is pushed; Work through D-121 is pushed; D-122 (storytelling redesign) is built locally, not yet committed. Next from the audit: stage/recency filter; then PA.

**2026-12-27 Draft shift by game (D-160), v3.4.0, local branch `feat/fearless-draft-shift`, not pushed.** README corrected (no Turnaround, no AI-written plan, no hosted demo). 368 tests, e2e 53/53. Demo video ready (2:59, generic story with a Fearless scene). Open for submission: real JetBrains work in `docs/jetbrains-log.md`, hosted demo, `docs/methodology.md`, Devpost text, organiser permission for names and statistics in public.

**2026-11-24 Ask stratejaiz (engine mode, D-158/D-159) done, tagged v3.3.0 (rail icon: AI sparkle).** 363 tests, e2e 52/52, web build clean. Parser: dev 80/80; held-back sets 34/40, 34/40, then 38/40 (95%) after a second fix round.

**2026-11-24 Snowball / Comeback rates are the raw record behind their n (D-157). Pushed as v3.2.1.** 263 tests, e2e 46/46.

**2026-11-24 Analytics audit (D-155) and all fixes (D-156): draft chance side-once, crash guard, true led/trailed n, lane-keeping mirror, item ownership, planner delta DR, raw-count matchups, first-pick input; circle gauges back, wider score card. Pushed as v3.2.0.** 261 tests, e2e 46/46.

**2026-11-24 Analyst Console interface (D-153): new fonts, graphite tokens with one Ember accent, square corners, cut-corner primary buttons, mono labels, Ember tabs and rail, chart grid, both themes at AA; no round shapes (D-154): cut-corner tree nodes, octagon gauges, diagonal-cut bars, diamond pins. Pushed as v3.1.0.** 195 tests, e2e 46/46.

**2026-11-24 Settings redesigned (D-152): theme, motion and first patch filter; six more engine settings; fixed rules; formula library with calculators. Pushed as v3.0.0.** 195 tests, e2e 46/46.

**2026-11-24 Story redesign (D-149): smooth win-chance curve with numbered moments and hover tooltips, what-if paths, if/then decision trees (win after, timing, their share, second step), option explainer drawer; Swings tab and minute-by-minute detail removed (D-150); Objectives & fights told as a story (D-151); team pickers, data-scope note and ward layer (D-148). Pushed as v2.3.0.** 194 tests, e2e 46/46.

**2026-11-24 Match v1 removed; Stratejaiz is the home screen; Champions and Orgs redesigned (D-143); team-aware draft start (D-144) with a formula-first 'How is this computed?' explainer (D-145, D-146) and the linked-teams gate with a coverage line (D-147), pushed as v2.2.0.** 193 tests, e2e 46/46.

**2026-11-24 Story upgrades (D-134..D-137) and Match V2 refinements with Match v1 retired from the rail (D-138) the draft playbook with fast/slow starts (D-139) decision moments in Play the plan (D-140) the plan-first win bar with the inline stage layout (D-141) and decisions on the timeline (D-142), pushed as v2.1.0.** 190 tests, e2e 46/46. Before that: Play the plan v2 (D-133) pushed as v2.0.1; release notes in `CHANGELOG.md`. (D-124..D-132 in v2.0.0). 171 tests, e2e 43/43.

**2026-11-24 One pick board (D-130), pushed as v2.1.0.** Strip and role board merged; turn-based pick cells with the role picker.

**2026-11-24 Answer points + back to scouting (D-129), pushed as v2.1.0.** 165 tests, e2e 41/41.

**2026-11-24 Game plan page (D-128), pushed as v2.1.0.** Draft and game plan split into two pages with a sliding transition (`#match2/open` → `#match2/plan`).

**2026-11-24 Open Match (D-127), built locally, pushed as v2.1.0.** Draft coach at `#match2/open` (`/v1/draft/coach`, gold `draft_responses`), then the game plan. 165 tests, e2e 41/41.

**2026-11-24 Match V2 (D-126), built locally, pushed as v2.1.0.** Clean scouting flow (`#match2`): pick two teams + patch, Analyze, overall team score (`/v1/teams/{id}/scorecard`), quick insights checklist, who they play with stats and builds. 162 tests, e2e 40/40.

**2026-11-24 Draft story layer (D-124), built locally, pushed as v2.1.0.** Phase-aware ranked draft cards at the top of Match › Draft (`POST /v1/draft/story`). 160 tests, e2e 39/39.

**2026-11-24 Total redesign (D-123), pushed and tagged v1.0.0 (stable).** Match Bar on every screen, one Match room (Scout, Draft, Game plan zones; Post-game = Review), role icons, Build Lab (`GET /v1/champions/{c}/lab`) with synergy (new gold `champion_synergy`), builds under every drafted champion (`POST /v1/champions/builds`), Champions grid + champion page, Teams quick switch. 157 tests, e2e 38/38. Post-game is still the Turnaround placeholder (PA).

**2026-11-24 Storytelling redesign (D-122).** Workflow rail (Opponent, Draft, Game plan, Review + Library), ranked insight cards with an evidence drawer, `POST /v1/insights`; opponent habits moved from Prep to Opponent. 152 tests, e2e 36/36. Follow-up: the Draft story layer.

**2026-11-23 Prep Studio (D-121).** Four calm pages (Brief, Game story, Lanes, Objectives & map), one main visual each, with animations; replaces D-120's tabs. 149 tests, e2e 35/35.

**2026-11-23 Prep decluttered (D-120).** Glance strip, four icon tabs, phase lens, Coach / Analyst view, icon map layers with one insights box; legends now open from a header Legend drawer on Champions, Draft and Prep. 149 tests, e2e 35/35.

**2026-11-23 Player duels (D-119).** Each role's players vs the role average (CS, gold, damage, vision, kill participation, deaths) with standouts; `POST /v1/match/players`. 149 tests, e2e 35/35.

**2026-11-23 Fight if/then cards and Baron beat (D-118).** Their own after-a-fight and after-an-ace cards lead the if/then section; Play stops at their usual Baron. 147 tests, e2e 34/34.

**2026-11-23 Baron and teamfights (D-117).** Baron buff conversion both ways, first Baron, teamfights by phase, follow-ups, death timers and a fight-areas map layer; `GET /v1/fights/{team}`. 147 tests, e2e 34/34.

**2026-11-23 Dragons and Herald (D-116).** Soul by element, first drake / soul / Elder rates and Herald drop habits on Prep, plus a map layer, a phase timing and a Play beat; `GET /v1/dragons/{team}`. 145 tests, e2e 33/33.

**2026-11-23 Vision map (D-115).** Their control-ward habits on the Prep map (Where / vs league, gaps) and a Their vision panel; `GET /v1/vision/{team}`; 4 new gold tables. 143 tests, e2e 32/32.

**2026-11-23 Team logos dropped (D-114).** No logos or crests (licence section 6; logos are not Riot assets). Untapped-data audit delivered to the owner; nothing built from it yet.

**2026-11-23 Champions legend (D-113).** Explains n, low data, pick/ban/presence, lane %, GD15, team record and pts (percentage points).

**2026-11-23 Counter folded into Champions (D-112).** Champion card with counters, strong into and teams; `POST /v1/counter/into`; Counter screen removed from the rail. 141 tests, e2e 31/31.

**2026-11-23 Play the plan (D-111).** Play on the Prep scrubber is a narrated story: beats from the engine (`story`), animated map overlay, caption card, phase card, beat list, momentum ribbon. 140 tests, e2e 30/30.

**2026-11-23 Game plan (D-110).** Prep redesigned as a coach's game sheet: win conditions, phase plan, lane rows, if/then cards, what-if scenarios, sticky map rail, floating scrubber. `POST /v1/match/plan`. 139 tests, e2e 30/30.

**2026-11-23 Lane estimates (D-109).** Thin matchups blend in player form; coverage judges our own pick; comfort-pick badge; Settings lane card. 136 tests, e2e 29/29.

**2026-11-23 Usage score + Settings (D-108).** Quick-load lineups on the Draft Score; Settings screen with a live preview for the usage score. 133 tests, e2e 29/29.

**Next (2026-11-23, owner):** quick-load lineups and a central usage score with a Settings screen (D-108), then more refinements, then PA (Turnaround).

**2026-11-23 Draft layout (D-106).** Pick from the Draft Score (popover with [i] reasons), board/series/bans in tabs, their comfort under the score. Build, 127 tests, e2e 26/26.

**2026-11-23 Basis-only scoring (D-105).** Draft score and Match Prep count only lanes with 10+ games of the pairing; answers need 10+ games; off-role flags; Reset game / series. Owner's stale test draft cleared. 127 tests, e2e 26/26.

**Next (2026-11-23, owner):** more interface refinements, screen by screen, then PA (Turnaround). AWS deploy waits on the owner's profile and `.env` secrets. JetBrains evidence still needs real Junie / AI Assistant tasks (D-99).

**2026-11-23 Draft analysis (D-104).** Draft now starts with opponent + patch, then playbook (usual picks with items, game plays), live draft score (win-chance estimate, lanes, comfort, counter coverage) and the existing board. 126 tests, e2e 26/26.

**2026-11-23 Orgs (D-103).** Scout → Orgs: org-first dossier with W-L, patch filter, roster, form and full head-to-head (aggregates); Champs is now the first screen. 123 tests, e2e 24/24.

**2026-11-23 Interface cleanup done (D-102).** Desktop only; map/habits layout, clustered timeline markers (0 overlaps, was 20), draft series/side controls in the lineup drawer, Champions row fix. Regression in Chrome (draft flow, scrub with no timeline requests, marker jump) and gates green: 120 tests, e2e 22/22.

(Superseded) PA was next after the cleanup; interface refinements came first. AWS deploy waits on the owner's profile and secrets. JetBrains evidence: PU was built by Claude (D-99), so Junie / AI Assistant work must be logged on other tasks before submission.

**2026-11-23 Team records (D-101).** Who picks each champion and how well: ban cards show the opponent's record (e.g. Gen.G 16/19 on Galio, 71% vs 47% avg), Scouting has Signature picks, Champions rows expand to every team. 120 tests, e2e 22/22.

**2026-11-23 Champions screen (D-100).** New rail entry: every champion's pick/ban/presence/win rate with n over 1,735 games and 28 patches, filter by role/patch/name. 117 tests, e2e 21/21.

**2026-11-23 PU done (D-99).** Coach Board redesign live locally: icon rail with #hash routes, topline (sample-size switch, theme, export), matchup strip with Edit lineup, Match Prep board (eval bar, dimmed minimap with portraits, Now card, ranked options, lane tiles, player rows, habits, sticky scrubber), restyled Draft Board, Counters, Scouting, Review placeholder. Chrome regression passed (scrub sends no timeline requests, marker jump, override, export, row detail, play, low-data badges stay visible with sample sizes hidden; D-96 draft flow end to end). 115 tests, e2e 20/20. Not checked: phone widths in a real browser (window resize was refused). Next: PA.

**2026-11-23 P8 done.** Chrome click-through passed: draft game 1 -> Finish (10 locks) -> game 2 -> Send to Match Prep; enemy change recomputes in ~0.23 s (150 ms debounce + 72 ms request); scrubbing 0:00-35:00 sends no timeline/prep requests (decision options fetch once per decision point, cached); override, Export .md, Counters with locks, Scouting exports all 200. Two handoff bugs fixed (role order, off-meta champion in Setup). Deploy bundle 38 MB, 520 PNGs, no raw data; `scripts/e2e-image.sh` 20/20. Screenshots in `docs/screenshots/`. Override curve (D-98) and prep export game number fixed after review. Next: PU U1 in Junie (owner), Claude reviews.

**2026-11-23 Draft Board built (D-96):** approved mock implemented; 112 tests, ruff, `npm run build`, `stratejaiz e2e --spawn` 19/19 green; Chrome click-through: game 1 drafted (20 slots) -> Finish game locks 10 -> game 2 drafted with locked champions disabled -> Send draft to Match Prep fills both comps and computes. Next: full click-through with screenshots + GIF (scrub, options, override, exports), `scripts/e2e-image.sh`.

**2026-11-23 latest:** Data Dragon imagery is in (D-95): champion/item icons in Setup, player and enemy cards, Counters; the minimap under the Match Prep map. 110 tests, ruff, `npm run build` and `stratejaiz e2e --spawn` (19/19) green. Draft Board mock published for approval (D-96). Next: owner approves the mock, then rebuild the Draft Board (pick suggestions, 20-slot live draft), then the full Chrome click-through end-to-end with screenshots. Then PA, AWS deploy (owner profile + secrets), final redesign last.

P0 code done 2026-11-23: Python 3.14 via uv, `engine/src/stratejaiz/` layout, D-12 dependencies
pinned exact (7-day cutoff in `[tool.uv] exclude-newer`), ruff + pytest (11 tests green, including
the real-feed smoke test), CLI stubs, `config.py`, `.env.example`, data guard hook, MIT `LICENSE`,
PyCharm run configurations, `api-requests/`.

Owner items still open for P0 exit:
1. PyCharm: set the project interpreter to `.venv` (the SDK still names `~/Projects/C9-hackathon/.venv`)
   and drop the stale `src` source root; check the six run configurations work.
2. Run the first Junie task and log it, plus the PyCharm setup, in `docs/jetbrains-log.md`.
3. Fresh clones run `scripts/install-hooks.sh` once to install the data guard.

P1 done 2026-11-23 (one day early). `uv run stratejaiz build` ingests all 745 series in ~20 s
(4 workers) and re-runs in 0.1 s. Exit criteria:
- 1,739 games (= `meta/games.csv` LoL rows; meta flags 2 as unfinished, but both feeds have a winner).
- Replayed K/D/A = final snapshot for all 17,390 players (0 / 52,170 mismatches).
- Exactly one winner per game; 0 winner mismatches against meta.
- 6-player teams explained: bench substitutes with no champion (`played = false`). One game
  (`3ac8f0c2…`, series 2782482) has 4 players filed under the wrong team versus its draft; it stays
  in bronze and P2 excludes it (D-65).
- Report: `var/bronze/report.json`.

P1 task 5 (Riot crawler, phase PR) waits for Nov 28 and a fresh key from the owner.

P2 done 2026-11-23. `uv run stratejaiz build` now also writes 8 silver tables (~2 s; skipped when
bronze and silver code are unchanged). Exit criteria:
- Every team-game has 5 distinct roles (0 exceptions; 1 game excluded under D-65).
- Main-role share 99.1% pooled (jungle 99.6, support 99.9, mid 98.9, top 98.5, bot 98.5);
  5 of 268 players (n ≥ 5) below 95%. Baseline was ~82% for lanes. Champions per role and the
  main roles of 28 well-known pros all check out.
- Fearless: 568 multi-game series, 0 champions repeated from an earlier game; draft picks = the
  champions played in 100% of games.
- Unit tests: zones, role assignment, as-of frames, lock sets, plate parsing (50 tests total).
- **Owner:** hand-check the 20 games in `var/silver/role_check.md` (exit: ≥ 19/20 fully correct).

P3 done 2026-11-23. `uv run stratejaiz build` now ends with a static step: Data Dragon for all
28 game patches (exact version for every one), cached in `var/ddragon/` (69 MB; first fetch ~5 min,
then 0.5 s offline). Exit criteria:
- 0 unmatched names: 211 GRID item names and 156 champion names, joined per patch.
- Every GRID item has a class and a cost (completed 111, component 63, boots 15, consumable 7,
  support 6, starter 6, trinket 3).
- Unit tests on hand-written fixtures: normalisation, aliases, version choice, class rules, cache.
- R cooldowns per rank (and Q/W/E) per champion per patch, for P4 ultimate stats; 363 icons cached.
- D-70 accepted: the offline fallback is the cache, not a money-drop cost table.

P4 done 2026-11-23. `uv run stratejaiz build` ends with a gold step: 29 tables (the 25 in the
phase doc plus 4 variants: champion-level gold curves, inventory vs a specific enemy laner, team-level
jungle paths and jungler whereabouts) in ~2 s, written to `var/gold/` with their mergeable sufficient
statistics in `var/gold/suff/`. Exit criteria:
- Built from silver in 1.8 s (target < 2 min).
- Unit tests: shrinkage toward the prior, histogram quantiles, lift support guard, Fearless pool
  depletion over 5 games, patch and entity weights, and `merge(A) + merge(B) == batch(A ∪ B)` on real
  silver for matchups, gold curves and item timing (73 tests total).
- Spawn spot checks pass: earliest first grubs 6:00, Herald 15:00, Baron 20:00.
- Clock fixes found on the way: bronze ignores clock spikes (728 events, 105 games); silver excludes
  3 more games (1 remake, 2 with broken clocks) on top of D-65, so silver has 1,735 games (D-73).
- D-73 (exclusions) and D-74 (team/player weighting; recency doubling deferred to PA) accepted.

Repo: private GitHub remote `denmarkamanodaya/stratejaiz` created 2026-11-23 (owner yes); public
at submission (D-82).

P5 done 2026-11-23. `uv run stratejaiz train` (~72 s) fits every model on patches before 16.7,
scores it on 16.7+ (36,810 team-frames; series never straddle the split), refits on all games and
saves to `var/models/`. `uv run stratejaiz eval` writes `docs/eval/2026-11-23-models.md`. Exit criteria:
- M1: holdout log loss 0.5455 vs baseline 0.5629, **3.1% better: the 5% target is missed** (D-76).
  ECE 0.024; reliability data saved. M1 is served because it beats the baseline.
- M2 winner recorded: M2 (0.6871) beats the P4 table (0.6966) and side-only (0.6887) (D-77).
- M5 vs M1: M5 0.5483 vs M1 0.5455, so M1 stays the planner's evaluation (D-79). M7 vs league:
  team-aware 1.7060 vs league 1.7074, team-aware served (D-80).
- Latency: M3 query 0.2 ms, M2 0.1 ms; M1 0.55 ms single-threaded (8 ms with default OpenMP
  threads, so serving pins one thread, D-81).
- M4 sanity: taking Baron has positive dWP in 100% of 105 late states; quiet 3 minutes dWP +0.0002.
- Unit tests: feature build on synthetic frames, no series in both train and test, FM gradient
  check, state index, action labels (incl. the unsigned-count bug), policy, spike bumps (81 total).
- Not built: the draft win model (stretch, first on the cut list).

P6 done 2026-11-23. `engine/src/stratejaiz/planner/`: M6 transitions over M3 neighbours,
legal moves from observed objective windows, beam-4 depth-3 expectimax over M7's top-3 replies
(from the opponent's side) with M1 as the leaf (D-79), DR option ranking at the root, builds vs the
enemy comp, and spike windows. `stratejaiz eval` also writes `docs/eval/2026-11-23-planner.md`.
Exit criteria:
- One plan: 15 ms (p95 16 ms) without branches, ~40 ms with branches; DR options 13 ms; builds and
  spikes 20 ms, so Match Prep fits well under 1 s (assembled in P7).
- Sanity: Baron never before its window (0 of 300 plans); with a 4,000+ gold lead after 15:00 the
  first move is an objective in 100% of 100 states; uniform replies change the first move in 35%
  of states vs strong-habit opponents (37% vs any).
- Unit tests on a synthetic state space: best line, pruning (0 < n < 15), fallback flag, Baron
  window, DR recovering truth with either model right, overlap guard (91 tests total).
- Backtest (in-sample, includes success bias): teams that did the planner's first move gained
  +7.7% WP over 9 minutes vs the rest (90% interval +3.2% to +13.4%).
- Known limitation (D-83): objective labels mean "took it successfully", so lines assume success
  and reset/farm is never a first move; the UI says "pros who took X", and DR options show reset.

P7 built 2026-11-23. `advise/` (9 pure advice functions), `api/` (FastAPI, Pydantic schemas,
password gate, exports), `stratejaiz serve|demo|package|hash-password`, and `docs/eval/2026-11-23-api.md`.
Exit criteria:
- Endpoint tests on synthetic inputs plus real-artefact checks (105 tests): 401 without the cookie,
  error envelope, Fearless locks over a 3-game series never suggested (draft board and counters).
- p95 over 200 varied requests, one thread: timeline 81 ms (< 300), prep 28 ms (< 1 s), decision
  55 ms (< 300), every other endpoint <= 53 ms (< 100).
- Timeline payload 322 KB (< 1 MB); a test asserts every guidance field carries n.
- Not yet: generated TS types (`npm run gen:api` needs `web/`, P8, D-89); hosted mode reading S3
  snapshots and the ingest endpoints (PA); narrate (P9).
- First deploy (D-48: AWS Lambda container + Function URL) is ready to build from
  `var/deploy/bundle` (30 MB: gold 24 MB, models 4.8 MB, static 260 KB) and waits for the owner:
  AWS account + region, an apply yes, Docker, and the demo password (D-86, D-87).

Committed locally 2026-11-23 (not pushed, per the owner): `.idea` tidy + P7 feature.

Deploy decisions taken 2026-11-23 (D-86, D-92): M3 hosted with scrambled game/series ids;
Lambda container in us-west-2 in a new dedicated profile; owner creates the password hash and
session secret. Scripts ready: `scripts/deploy-aws.sh`, `scripts/teardown-aws.sh` (not run yet).

Owner priority (2026-11-23): run locally and test end to end before anything goes to AWS (D-93).
- Stage 1, local server: `uv run stratejaiz e2e --spawn`: **19/19 checks pass** (auth flow, every
  endpoint, Fearless locks, 71-frame timeline with n, exports, OpenAPI). It caught a real bug: the
  session cookie was `Secure` on plain HTTP, so login never stuck locally; fixed and tested.
- Stage 2, the deploy image in local Docker: `scripts/e2e-image.sh`: **19/19 checks pass** (container
  memory 638 MB, fits the 2 GB Lambda; calls 2-158 ms).
- Stage 3, AWS: only after stages 1-2 pass; same `stratejaiz e2e --base <url>` checks.

Owner steps before the first deploy:
1. Create the dedicated AWS profile (ECR, Lambda, IAM role permissions) and share its name.
2. Start Docker Desktop.
3. `uv run stratejaiz hash-password` and a session secret into `.env` (hash single-quoted).
4. Say go: then `STRATEJAIZ_AWS_PROFILE=<name> scripts/deploy-aws.sh` and the hosted exit checks
   (401 without cookie; timeline p95 < 500 ms on the host).

P8 in progress 2026-11-23: `web/` (React 19 + Vite 8 + TypeScript 5.9 strict, vanilla CSS tokens from
the approved mock). Runs locally: `uv run stratejaiz serve` then http://localhost:8000 (FastAPI serves
`web/dist`), or `cd web && npm run dev` on :5173 with the API on :8000. Match Prep follows the mock
(setup, verdict + override + export, map with safe lines / jungler likelihood / threat zones, player and
enemy cards, event track + scrubber + play, options at decision points); Draft Board, Counters and
Scouting are working first versions. Driven in Chrome on real data; `npm run build` green.
Still to do: draft board static mock for owner approval, Junie task (event track), icons, PA review/
Turnaround modes, light-theme screenshots for the README, browser end-to-end of the full flow.

## Cut order if behind

Cut in this order: 1. draft win model (stretch) → 2. WPA per player (keep turning points) →
3. state overrides on the timeline → 4. Claude narration polish → 5. threat-zone hexbin layer →
6. planner depth (3 to 2) → 7. "their surprises" panel.

Never cut: data guard, role inference, M1/M5, Match Prep with the scrub timeline (items, gold/level,
safe lines, jungler whereabouts, decision options), ad-hoc ingest + review basics, **Turnaround core**
(regret, Bayesian update, revised plan, apply), submission checklist.

Hosting (decided at P7 with an owner yes): Lambda + S3 (≈ $0, cold start) or one small always-on
container + S3 (≈ $10–20/month, instant). Both support ingest (`docs/07-adhoc-ingest-and-review.md` §3).

## Open items

| Issue | Impact | Resolution |
|---|---|---|
| Licence for our code not confirmed | A public repo needs an open-source `LICENSE` detectable in GitHub's About section | Default MIT (D-18); owner confirms in P0 |
| ✅ Hosted demo vs data licence (resolved 2026-11-21) | — | Organisers: a password-protected web demo is allowed and encouraged (D-42) |
| Demo host not chosen | Needed for the first deploy at the end of P7 | Owner picks by Dec 28; default recommendation in D-43 |
| ✅ Riot assets in the app and video (resolved 2026-11-21) | — | Organisers: Riot assets are allowed (D-44) |
| ✅ Riot Developer Portal (closed 2026-11-21) | — | Owner already has a Riot developer account; no further action (D-50) |
| JetBrains depth is a scored criterion | Shallow JetBrains use loses Stage 1 or Technological Implementation points | JetBrains usage plan in `docs/05-rules-and-judging.md`; real Junie tasks every phase; log kept from P0 |
| ✅ GRID API (resolved 2026-11-21) | — | Not allowed; the provided files only. The Riot API is allowed → phase PR |
| ✅ Licence (resolved 2026-11-21) | — | MIT confirmed |
| ✅ Demo host (resolved 2026-11-21) | — | AWS. Account and region are confirmed at P7, with an owner yes per apply |
| ✅ Riot API key (ready 2026-11-21) | — | Owner holds the key and a Riot developer account; ask for the key when the PR crawler is ready (~Nov 28); it goes in `.env` only |
| ✅ Junie (activated 2026-11-21) | — | PyCharm Pro + Air + Junie active; WebStorm not needed |
| Lane role inference only ~82% for top/mid/bot | Wrong roles corrupt matchup and counter stats | P2 role inference v2; exit needs ≥95% |
| Pro matchups are sparse (108 pairs with 10+ games) | Counters for niche champions are unreliable | Shrinkage + `low data` flag (P4); M2 and M5 (FM embeddings) pool strength (P5) |
| (action, reply) pairs may be sparse for the planner | Thin data could make lines look confident | n ≥ 15 pruning, action-only fallback, depth 2 if needed (P6) |
