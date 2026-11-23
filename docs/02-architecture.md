# 02 · Architecture

## Pipeline

```
$STL_DATA_DIR (read-only GRID feeds + meta)
   │  stratejaiz build
   ▼
var/bronze/   narrow event rows per series (Parquet)              P1
   ▼
var/silver/   games, participants+roles, purchases, objectives,   P2
              kills, frames (30 s grid)
   ▼   + var/ddragon/ (static items/champions per patch)           P3
var/gold/     matchups, item timing/lift, gold curves, objective  P4
              windows, ult usage, heatmaps, jungle paths, scouting,
              champion profiles, power spikes, dossiers, identity,
              head-to-head, draft priors
   │  stratejaiz train
   ▼
var/models/   M1 WP, M2 lane matchup, M3 state index, M4 action    P5
              value, M5 comp-aware WP (FM), M7 opponent policy
   │  planner (M6 transition + expectimax search, at request time) P6
   │  stratejaiz serve (loads gold + models into memory)
   ▼
FastAPI /v1/* (main: /v1/match/prep) ◄── debounced ── web/ SPA    P7, P8
   └── /v1/plan/narrate → Claude (engine JSON in, words out)      P9
```

**Ad-hoc ingest (PA):** one uploaded series runs through the same bronze/silver transforms in
memory. Its per-game contributions are merged into the gold tables, which are stored as mergeable
sufficient statistics. The raw upload is discarded, so the hosted app holds aggregates only
(`07-adhoc-ingest-and-review.md`).

A second input, `var/riot/raw/` (high-elo solo-queue matches + timelines from the Riot API, phase PR),
feeds the same silver schemas with `source = 'soloq'`. Pro rows carry `source = 'pro'`. Every gold
table keeps the two apart and reports n per source.

Each layer is rebuilt from the one above it. A layer is skipped when its inputs' hash has not changed
(manifest in `var/manifest.json`).

## Engine package (`engine/src/stratejaiz/`)

| Module | Job | Pure? |
|---|---|---|
| `config.py` | Reads env once (`STL_DATA_DIR`, `VAR_DIR`, `ANTHROPIC_API_KEY`, `NARRATE_ENABLED`) | Composition |
| `sources/` | `LocalFeedSource` (GRID zst files, pro); `RiotApiCrawler` (batch high-elo solo queue, phase PR; no runtime calls) | Adapter |
| `ingest/` | Envelope → bronze rows: game tracking, rollbacks, undo, clock carry-forward | Pure transform + IO edge |
| `model/` | Silver tables; `roles.py` role inference | Pure (Polars) |
| `static/` | Data Dragon fetch + cache; aliases; item classes | Adapter + pure |
| `stats/` | Gold tables: shrinkage, quantiles, lifts, heatmaps | Pure |
| `ml/` | Feature build, training (M1–M5, M7, numpy FM), evaluation, model load, inference | Pure core + file IO |
| `planner/` | `transition.py` (M6), `actions.py`, `search.py` (expectimax/beam), `evaluate.py` (doubly robust option values, overlap guard, regret), `builds.py`, `spikes.py` | Pure |
| `stats/merge.py`, `ingest/upload.py`, `ml/registry.py` | Ad-hoc ingest: validation, contribution merge, champion–challenger registry (PA) | Pure + IO edge |
| `advise/` | `match_prep`, `timeline_frames`, `decision_options`, `review` (post-game, PA), `turnaround` (after a loss, PA), `counter_picks`, `item_clock`, `game_plan_timeline`, `state_advice`, `scout_report`, `draft_board` | Pure functions over loaded tables/models |
| `narrate/` | Claude adapter (P9) | Adapter |
| `api/` | FastAPI app, Pydantic request/response models | Driving adapter (thin) |
| `cli.py` | `build`, `train`, `eval`, `serve` | Composition |

Rule: `advise/`, `stats/`, `model/` and the `ml/` core never read env or files. They get tables and
models as arguments, so they are testable with synthetic data.

## Key tables (Parquet)

| Layer | Table | Grain | Main columns |
|---|---|---|---|
| bronze | `events` | event | series_id, game_id, seq, idx, event_id, clock_s, type, actor/target type + id, actor_team_id, target_name, x, y, in_base, target_x, target_y, assists (kills), reverted (undone purchases and their undo) |
| bronze | `player_snapshots` | player × 10 s of game clock (merged full state) | game_id, clock_s, player_id, team_id, side, champion, money, net_worth, total_gold, xp, kills, deaths, assists, x, y |
| bronze | `draft` | draft action | game_id, seq, team_id, action, champion, champion_id |
| bronze | `final_box` | player × game | series_id, game_id, game_number, duration_s, team, side, won, player, participation, played (false = bench substitute), champion, K/D/A, total_gold, net_worth, xp, damage dealt/taken, vision_score, minion/neutral kills |
| silver | `games` | game | game_id, series_id, patch, start, duration_s, blue/red team, winner |
| silver | `participants` | player × game | game_id, team_id, side, player_id, champion, role, role_conf (margin of the team-game's best role assignment), won, final K/D/A, gold, damage, vision |
| silver | `purchases` | buy or sell | game_id, player_id, team_id, clock_s, item_id, item (names filled corpus-wide), kind (undos removed; costs join from Data Dragon in P3) |
| silver | `objectives` | objective | game_id, clock_s, team_id, player_id, objective, subtype, lane |
| silver | `kills` | kill | game_id, clock_s, killer_id, victim_id, x, y, zone |
| silver | `frames` | player × 30 s | game_id, player_id, team_id, t, total_gold, gold, xp, level, K/D/A, x, y (last known), zone |
| silver | `team_frames` | team × 30 s | game_id, team_id, t, gold, xp, kills, towers, plates, inhibs, dragons, grubs, herald, baron_on, elder_on, won |
| silver | `series_draft` | series × game number | series_id, game_number, picks/bans in order, fearless_locked (champions played earlier in the series) |
| gold | (all P4 tables) | see `docs/phases/phase-4-stats.md` | finalised in `var/gold/<table>.parquet`; mergeable sufficient statistics in `var/gold/suff/`; every row has n, n_eff, low_data |
| static | `items`, `champions` | patch × item / champion | Data Dragon version, cost, class, tags, recipe, image; champion damage type, Q/W/E/R names and cooldowns |
| static | `item_map`, `champion_map` | patch × GRID name | GRID name -> Data Dragon key + the row above (P3 exit: 0 unmatched) |
| gold | `matchups` | role × champ × enemy champ × patch window | n, wr_raw, wr_shrunk, ci80, gd10, gd15, xpd15, lane_kill_rate, low_data |
| gold | `item_timing`, `build_paths`, `gold_curves`, `item_lift` | champ × role (× enemy) | quantiles p25/p50/p75, path frequency, lift, n |
| gold | `objective_windows`, `team_tendencies`, `player_pools`, `draft_priority` | global / team / player | timing quantiles, rates, pick/ban rate by draft phase and game number, n |
| gold | `ult_usage`, `heatmaps`, `jungle_paths` | champ × role × phase | first R clock, casts/game, hexbin counts, path frequency |
| gold | `champion_profiles`, `power_spikes` | champ × role | lane strength, scaling curve, spike clocks + WP bumps, objective/roam/damage shares, gold efficiency |
| gold | `player_dossiers`, `team_identity`, `head_to_head`, `draft_priors`, `meta_context` | player / team / team pair / patch window | habits, identity metrics, h2h results, pick/ban priors by slot and game number, n |

Map zones (for `kills.zone` and heatmaps): top lane, mid lane, bot lane, top river, bot river, four
jungle quadrants (blue/red × top/bot), two bases. Defined once in `model/zones.py` as polygons in
Summoner's Rift units.

## API (P7)

| Endpoint | Input | Output |
|---|---|---|
| `GET /v1/meta` | — | champions, roles, teams, patches, items |
| `POST /v1/match/prep` (main) | our team, our 5 champions, opponent team, their 5 champions, patch window, game number? | verdict, lane by lane, power-spike timeline, best line + branches by clock, builds, opponent dossier, Fearless note (`04-chess-engine.md`) |
| `POST /v1/match/timeline` | same + optional state override at t | 71 frames (0:00–35:00, 30 s): inventories, gold/level targets, safe lines, jungler whereabouts, gank risk, threat zones, markers, enemy expectations (`06-scrub-timeline.md`) |
| `POST /v1/match/decision` | same + decision point t | planner options at t (cached) |
| `POST /v1/ingest` · `POST /v1/ingest/sample` | one `.jsonl.zst` LoL series (≤ 6 MB) · none | what changed: games added, next-game Fearless locks, dossier deltas |
| `GET /v1/games/{id}/review` | game id | post-game review frames (WP curve, turning points, plan vs actual, ahead/behind, breaches) |
| `GET /v1/health/data` | — | calibration on new games, new-patch flag, drift, low-n list |
| `GET /v1/games/{id}/turnaround` | game id (a loss for the selected team) | why we lost (regret, draft, spikes, lane, objectives, surprises), belief updates, revised plan + plan diff (`08-turnaround.md`) |
| `POST /v1/match/prep` + `from_game` | as Match Prep + the lost game's id | Match Prep with the Turnaround applied |
| `POST /v1/counter` | role, enemy_champion, patch_window, fearless_locked, my_pool? | ranked unlocked counters (score, ci80, n, gd15, lane plan, core items, zones) |
| `POST /v1/draft/board` | series games so far (picks/bans), our team, opponent | Fearless lock set, opponent's remaining comfort picks, ban and pick suggestions |
| `GET /v1/export/{scout,draft}.{md,csv}` | same inputs as the source endpoint | downloadable report |
| `POST /v1/items/clock` | my_champion, role, enemy_champion, clock_s, gold | next item, on-track status, minutes to afford, counter items vs enemy |
| `POST /v1/plan/timeline` | my_team?, opponent_team?, my/enemy champions | phase windows with targets + if/then branches (ΔWP, n) |
| `POST /v1/state/advise` | clock_s, gold_diff, kills, objectives, trigger event? | similar pro states, next-action ΔWP table, recommendation |
| `POST /v1/scout` | opponent_team | draft priority, bans, objective habits, player pools |
| `POST /v1/plan/narrate` | output of the endpoints above | plan text (Claude), with each number traced |

Performance budget: p95 under 100 ms for every endpoint except `match/prep` (under 1 s, planner
included), `match/timeline` and `match/decision` (under 300 ms each) and narrate, on an M-series Mac.
FastAPI also serves the built SPA at `/`, and `stratejaiz demo` runs build → train → serve. Gold
tables (MBs) and models stay in memory.

## Web (P8)

React 19 + Vite + TypeScript strict, vanilla CSS tokens. The main view is the scrub timeline: all
71 frames are loaded once and scrubbed client-side, and the map is an original SVG built from
`model/zones.py` exported as JSON. `web/src/services/api.ts` is the only caller of `fetch`. Types come from `openapi-typescript` (generated from FastAPI's OpenAPI). Each input
change waits 150 ms (debounce), then sends a request; an `AbortController` cancels the stale one.

## Config (env keys)

| Key | Default | Used by |
|---|---|---|
| `STL_DATA_DIR` | `../stl-hackathon-2026-grid-starter` | build |
| `VAR_DIR` | `./var` | all |
| `ANTHROPIC_API_KEY` | none | narrate |
| `RIOT_API_KEY` | none | PR crawler only (development key, regenerated daily) |
| `DEMO_AUTH`, `DEMO_PASSWORD_HASH` | `off`, none | hosted demo password gate (P7) |
| `STRATEJAIZ_MODE` | `local` | `local` reads `var/gold/`; `hosted` reads versioned S3 snapshots and enables ingest |
| `GOLD_BUCKET` | none | hosted mode: versioned S3 bucket for gold snapshots and review frames |
| `NARRATE_ENABLED` | `false` | narrate (kill switch) |
| `VITE_API_URL` | `http://localhost:8000` | web |
