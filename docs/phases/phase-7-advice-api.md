# P7 · Advice engine + API

**Dates:** Dec 28–Jan 1 · **Depends on:** P4, P5, P6

## Goal

Pure advice functions behind a thin FastAPI, fast enough to recompute on every UI change. The main
call is **Match Prep**.

## Advice functions (`advise/`, pure)

| Function | Input | Output |
|---|---|---|
| **`match_prep`** | our team, our 5 champions, opponent team, their 5 champions, patch window, game number in series? | The full report in `docs/04-chess-engine.md`: verdict, lane by lane, power-spike timeline, best line + branches, builds, opponent dossier, Fearless note |
| **`timeline_frames`** | same as `match_prep` + optional state override at time t | 71 frames (0:00–35:00 every 30 s) per `docs/06-scrub-timeline.md`: inventories, gold/level targets, item-clock status, safe lines, jungler whereabouts, gank risk, threat zones, spike and objective markers, enemy expectations, decision points |
| `decision_options` | same inputs + decision point t | Planner best line + alternatives at t (cached) |
| `counter_picks` | role, enemy champion, patch window, **Fearless locked set**, my pool? | Ranked unlocked counters: score, ci80, n, GD15, lane plan, core items, zones |
| `item_clock` | my champion, role, enemy, clock, gold | Next item, on track / behind, minutes to afford, counter items vs enemy |
| `game_plan_timeline` | my/enemy champions, opponent team? | Phase windows (0–6, 6–14, 14–20, 20+) with targets; if/then branches from M4 |
| `state_advice` | clock, gold diff, kills, objectives, trigger?, both comps? | Similar pro states (M3), planner line from this state (P6), next-action ΔWP table |
| `scout_report` | opponent team | Team identity, draft priors by phase and game number, player dossiers, jungle paths, objective habits, head-to-head |
| `draft_board` | series so far (games 1..N picks/bans), our team, opponent | Fearless lock set, opponent's remaining comfort picks per player, ban suggestions (deny their best unlocked), pick suggestions (counters + synergy + our pool) |

## API (`api/`)

- `GET /v1/meta`
- `POST /v1/match/prep` (main), `POST /v1/match/timeline` (all frames; optional state override), `POST /v1/match/decision` (options at t), `/v1/counter`, `/v1/items/clock`, `/v1/plan/timeline`, `/v1/state/advise`, `/v1/scout`, `/v1/draft/board`, `/v1/plan/narrate` (P9)
- `GET /v1/export/{prep,scout,draft}.{md,csv}` ("no more spreadsheets")
- Pydantic models are the one source for shapes. `openapi-typescript` generates `web/src/generated/api.ts`.
- Startup loads gold tables + models once. Handlers call one advice function and shape its output.
- FastAPI also serves the built SPA (`web/dist`) at `/`, so judges run one process.
- `stratejaiz demo` = build → train → serve in one command (skips steps whose inputs are unchanged).
- `api-requests/*.http` (JetBrains HTTP Client) covers every endpoint with synthetic inputs.
- Planner output is a ranked list of options with trade-offs (D-33), never a single order.

## Modes and ingest wiring (PA)

- `STRATEJAIZ_MODE=local|hosted`. Hosted mode reads gold snapshots from versioned S3 and enables the
  ingest endpoints behind the password. Local mode reads `var/gold/`.
- Ingest endpoints (`POST /v1/ingest`, `POST /v1/ingest/sample`, `GET /v1/games/{id}/review`,
  `GET /v1/health/data`) are built in PA and mounted here.

## Hosted demo packaging (D-42)

- **Password gate:** the app checks one shared password, read from a host secret
  (`DEMO_PASSWORD_HASH`), compared in constant time. The login page sets a signed, HTTP-only session
  cookie; every `/v1/*` route and the SPA require it. It is off in local mode (`DEMO_AUTH=off`).
- **`stratejaiz package`** builds the deploy bundle: the Dockerfile, the built SPA, gold tables and
  models only (no bronze or silver), plus a manifest. The bundle is written to `var/deploy/`
  (git-ignored) and deployed from the owner's machine. The data never goes through CI.
- **First deploy** at the end of P7 (around Jan 1), with the host chosen in D-43, so hosting risk is
  found early. Every later phase redeploys.
- **Exit:** a request without the cookie gets 401; with it, `match/timeline` p95 < 500 ms on the host.

## Exit criteria

- Endpoint tests on synthetic fixtures (no real data committed), including a 3-game Fearless series
  where locked champions never appear in suggestions.
- p95 < 100 ms per endpoint, except `match/prep` (< 1 s, includes the planner),
  `match/timeline` (< 300 ms), `match/decision` (< 300 ms) and narrate, over 200 requests on the owner's Mac.
- `match/timeline` payload < 1 MB; a test asserts that every guidance field carries n.
- Generated TS types are up to date (`npm run gen:api` produces no diff).
