# CLAUDE.md

Guidance for Claude Code (and any coding agent) working in this repository.

## What this is

**stratejaiz** is a League of Legends scouting and game-plan engine for coaches and analysts. It is
built for the **Sky's The Limit 2026 – Cloud9 x JetBrains Hackathon**, Category 2 (LoL): Macro
Scouting & Draft Management System, with Fearless Draft support. Submissions close **Jan 12, 2027
11:00 PT** (Jan 13 03:00 AWST); our target is Jan 11. Rules, judging criteria and compliance:
`docs/05-rules-and-judging.md`. Engine first: data → stats → trained models → advice API. The UI is a simple React
SPA with boxes and forms.

The engine answers five questions, and recomputes whenever an input changes:

1. Which champion counters the enemy's pick, and how should that lane be played?
2. Where on the map does this matchup win and lose fights?
3. Which items, by when? ("by 5:00 have X, otherwise farm N more minutes")
4. What is the time-bound plan with if/then branches? ("kill landed: push; failed: reset and farm")
5. What does this opponent team usually do (draft, objectives, player pools)?
6. In a Fearless series, what is still unlocked, what should we ban, and what should we pick?
7. **Match Prep (the main feature):** given our team + 5 champions and their team + 5 champions,
   what is our best line by the clock (moves, items, builds), and how do we answer their habits?
   This is the "chess engine": champion profiles as pieces, a comp-aware win-probability model as
   the evaluation, expectimax search over the opponent's habitual replies (`docs/04-chess-engine.md`).
   It is shown as a **scrub timeline**: at every 30 s, each player's expected items, gold, level and
   safe line, the enemy jungler's likely whereabouts and gank risk, and options at decision points
   (`docs/06-scrub-timeline.md`).
8. **After a loss (Turnaround):** upload the game (or click "Load a new game"). Within 60 s, get why
   we lost (DR decision regret, draft, spikes, lane, objectives, their surprises), updated beliefs
   about them and us (Bayesian update), and a revised plan for the next game, applied to Match
   Prep with a plan diff (`docs/07-adhoc-ingest-and-review.md`, `docs/08-turnaround.md`). Online
   only; no offline or desktop build (D-51).

## Status

As of 2026-11-24: P0–P8 and PU (Coach Board redesign) done and running locally; local and Docker-image
end-to-end checks green (26). Added after PU: Champions screen (D-100), team-by-champion records (D-101),
desktop-only cleanup (D-102), Orgs screen (D-103), Draft analysis (D-104), basis-only scoring
(D-105: lanes and counters need 10+ games of the pairing), picking from the Draft Score with board tabs
(D-106), the Draft legend (D-107), a central usage score with a Settings screen and quick-load lineups
(D-108), and lane estimates that blend matchup games with player form, with designed tooltip cards (D-109), Prep rebuilt as a Game plan (D-110) Play the plan, a narrated story on the scrubber (D-111), Counter folded into Champions with a legend (D-112, D-113), no team logos (D-114), a vision map of their control wards on the Prep map (D-115), dragon soul by element plus Herald drops (D-116), Baron conversion plus teamfights (D-117), and their fight follow-ups as if/then cards plus a Baron Play beat (D-118), player duels against the role average (D-119), legend drawers on every legend screen (D-120), Prep Studio (D-121), the storytelling redesign: ranked insight cards and evidence drawers (D-122), and the total redesign (D-123): a Match Bar on every screen, one Match room (Scout, Draft, Game plan; Post-game = Review), role icons, and a Build Lab (build, counter build, synergy) with builds under every drafted champion, the Draft story layer (D-124): phase-aware ranked draft cards, Match V2 (D-126): a clean scouting flow with an overall team score, and Open Match (D-127): a pick-by-pick draft coach from the opponent's own data, then the game plan, and Play the plan v2 (D-133): champion tokens, items, levels and a power tug-of-war that animate the story, and story upgrades (D-134..D-137): faster engine, opponent thesis, game shape, mirror scorecard, visible certainty, what changed, win paths and side-aware fight spots.
Tunable values live in `var/settings.json` (defaults in `engine/src/stratejaiz/settings.py`). Since then: team-aware draft start with its explainer and linked-teams gate (D-144..D-147), team pickers and ward layer (D-148), the story redesign with decision trees (D-149), the Swings tab (D-150) and Objectives & fights as a story (D-151), v2.3.0; Settings with theme, more engine values and a formula library (D-152), v3.0.0; the Analyst Console interface with no round shapes (D-153, D-154), v3.1.0; the analytics audit and all its fixes (D-155, D-156), v3.2.0; raw Snowball/Comeback rates (D-157), v3.2.1. Screens in rail order (D-143): Stratejaiz (scout → draft → game plan: Brief, Game story, Lanes & builds, Objectives & fights, Swings), then Library: Champions, Orgs, Settings. Open: more interface refinements (owner-led), PA (Turnaround),
AWS deploy (waits on the owner), P9, PR, P10. The phase table
and next step are in `STATUS.md`. The plan is in `docs/`.

## Layout

```
stratejaiz/
├── engine/src/stratejaiz/   ingest/ model/ static/ stats/ ml/ planner/ advise/ api/ cli.py deploy.py e2e.py
├── engine/tests/            pytest; synthetic fixtures (plus real-var/ tests skipped when var/ is missing)
├── web/src/                 React 19 SPA: app shell (App.tsx), components/{shell,prep,draft,ui}, screens/,
│                            lib/ (pure helpers), services/api.ts (only fetch caller), styles/ (tokens + 4 sheets)
├── scripts/                 check-no-data.sh (data guard), e2e-image.sh, deploy-aws.sh, teardown-aws.sh
├── scripts/check-no-data.sh pre-commit data guard
├── docs/                    overview, data contract, architecture, models, phases/, eval/
└── var/                     derived data, caches, models (git-ignored)

../stl-hackathon-2026-grid-starter/   GRID data repo (read-only, sibling folder, never inside this repo)
```

## Commands

```bash
uv run stratejaiz build      # data repo → var/bronze → var/silver → var/static → var/gold
uv run stratejaiz train      # var/gold → var/models
uv run stratejaiz eval       # metrics → docs/eval/
uv run stratejaiz serve      # FastAPI + built SPA on :8000 (cd web && npm run build first)
uv run stratejaiz e2e --spawn     # end-to-end HTTP checks (36) against a throwaway local server
uv run stratejaiz package         # deploy bundle (gold + models + static + icons) → var/deploy/bundle
bash scripts/e2e-image.sh         # same checks against the Docker image
uv run stratejaiz openapi --out web/openapi.json && (cd web && npm run gen:api)   # regenerate TS types
uv run pytest                # engine tests
uv run ruff check . && uv run ruff format .
cd web && npm run dev        # SPA on :5173 (VITE_API_URL=http://localhost:8000)
cd web && npm run build      # tsc --noEmit + vite build
```

## Hard rules

1. **Never commit the hackathon data or anything derived from it.** That covers `.zst`, `.jsonl`,
   Parquet, databases, `meta/` copies, extracts, caches and model files. Read data from
   `STL_DATA_DIR` (default `../stl-hackathon-2026-grid-starter`). Write all derived output to `var/`.
   Run `git diff --cached --name-only` before every commit, and never `git add -A` blindly. If data
   was committed, stop and tell the owner; never push it. Licence: the data repo's `LICENSE.md` and `AGENTS.md`.
2. **Models and derived data stay on this machine** and are not used after the hackathon ends
   (licence 3(d), section 6). One exception: the organisers encouraged a **password-protected
   hosted demo for judges** (2026-11-21, D-42). It may hold gold tables + models only (never raw,
   bronze or silver rows), its password never enters the repo, and it is torn down after the hackathon.
3. **Numbers come from the engine; Claude writes the wording.** The narration step receives
   engine JSON only, never raw events. Every number in its text must appear in its input.
4. **Every stat shows its sample size (n).** Results with n < 10 are flagged `low data`, never hidden.
   Present associations as "what pros did and how often it worked", never as proven cause.
5. **Hackathon-speed code rules:** pytest on the engine, `ruff` lint + format, Python 3.14 via `uv`.
   Web: TypeScript strict, `tsc --noEmit` + `vite build` green. Not a dk-coding repo (no versioned units).
6. **Web rules (from `~/Projects/CLAUDE.md`):** vanilla CSS + custom-property tokens (no Tailwind,
   no CSS-in-JS); all API calls go through `web/src/services/`; env only via `import.meta.env.VITE_*`.
7. **Secrets** (`ANTHROPIC_API_KEY`, `RIOT_API_KEY`, `DEMO_PASSWORD_HASH`) live in `.env` (git-ignored); `.env.example` lists the keys.
   The GRID API is not allowed (D-45). Riot API data (phase PR) is shown only as source-labelled
   aggregates, never with player identities (D-46).
8. **Ask the owner before:** adding a dependency outside the approved list (`MEMORY.md` D-12),
   adding a git remote, pushing, or calling a paid API beyond the P9 budget.
9. **JetBrains evidence is a submission requirement.** Commit `.idea/` (not `workspace.xml` or
   `shelf/`) and `.junie/`. Add a dated entry to `docs/jetbrains-log.md` whenever a JetBrains tool
   (PyCharm, WebStorm, Junie, JetBrains AI) does real work.
10. **The repo becomes public at submission** (Category 2, MIT licence). Write every committed file
    as if judges will read it: no secrets, no data, no raw rows in docs or tests; aggregates only.
11. **Coaching tool, not a live in-game overlay. Options, not orders.** Riot's developer policies
    (binding through the rules) list "apps that dictate player decisions" as unapproved. Present
    ranked choices with trade-offs; never "you must" wording.
12. **Riot boilerplate** (exact text in `docs/05-rules-and-judging.md`) goes in the README, app
    footer and video end card. Riot assets (names, Data Dragon champion/item icons) are allowed by the
    organisers (D-44). No copyrighted music in the video.

## Read first

1. `STATUS.md`: where we are; `CHANGELOG.md`: release notes per tag.
2. `docs/00-overview.md` → `01-data-contract.md` → `02-architecture.md` → `03-models.md` →
   `04-chess-engine.md` → `05-rules-and-judging.md` → `06-scrub-timeline.md` → `07-adhoc-ingest-and-review.md` → `08-turnaround.md`.
3. The phase doc you are working on, in `docs/phases/`.
4. `LEARNING.md`: data gotchas that already cost time.
5. The data repo's `AGENTS.md` and `README.md` before touching the feeds.

Trust order: code > this file > `docs/` > `MEMORY.md` > chat history.

## After finishing work

Update `STATUS.md` (phase status, next step), `LEARNING.md` (new gotchas, dated) and `MEMORY.md`
(new decisions as D-N). Do it unprompted.
