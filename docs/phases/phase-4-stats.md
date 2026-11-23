# P4 · Stats engine (gold tables)

**Dates:** Dec 5–11 · **Depends on:** P2, P3

## Goal

Every descriptive answer the coach needs, precomputed, shrunk where sparse, and always carrying n.

## Common rules

- Two sources (phase PR): `pro` (GRID) leads; `soloq` (Riot API, high elo) is the prior and the
  fallback. Shrinkage priors come from solo queue where n allows. Every row reports `n_pro` and
  `n_soloq`. Skill order, runes and summoner spells come from solo queue only and are labelled so.
- Patch weighting: weight = 0.5^(patch distance / 3); the user can also hard-filter a patch window.
- Every row carries `n` (raw games) and `n_eff` (weighted). `low_data = n < 10`.
- Pure functions in `stats/`, tested on synthetic data.
- **Mergeable sufficient statistics** (for ad-hoc ingest, `docs/07-adhoc-ingest-and-review.md`):
  - every table is stored as counts, sums, sums of squares, fixed-bin histograms, hexbin counts and shrinkage inputs;
  - quantiles, rates and intervals are derived from those on read;
  - each table has `contribution(game)` and `merge(snapshot, contribution)`;
  - property test: `merge(A) + merge(B) == batch(A ∪ B)`.

## Tables

| Table | Content | Answers |
|---|---|---|
| `matchups` | Per role × my champion × enemy champion: WR raw/shrunk (beta-binomial prior = my champion's role WR), 80% interval, GD@10, GD@15, XPD@15, lane kill/death rate, first blood in lane | Counter pick |
| `champ_role_baseline` | Per champion × role: WR, pick/ban rate, presence | Prior + fallback |
| `item_timing` | Per champion × role × completed item: purchase clock p25/p50/p75, share of games built | Item clock |
| `build_paths` | Top 3 completed-item sequences per champion × role, with frequency and WR | Build |
| `gold_curves` | Per role × minute: `total_gold` p25/p50/p75 and gold rate | Minutes to afford |
| `item_lift` | Per champion × role × enemy champion × item: smoothed lift vs role baseline (min support 8) | Counter items vs B |
| `objective_windows` | Global and per team: first dragon/grubs/Herald/tower/Baron clock quantiles; contest rate | Plan phases |
| `ult_usage` | Per champion: first R clock, R casts/game, share near objectives/kills, R cooldown (P3) | Ability notes |
| `heatmaps` | 500-unit hexbin kills/deaths per champion × role × phase (0–6, 6–14, 14–20, 20+) | Map zones |
| `jungle_paths` | First 3 camps order (start side), first gank lane and clock, per jungler and per team | Map + scouting |
| `draft_priority` | Per team: pick/ban rate by draft phase (B1–B3, P1–P3, B4–B5, P4–P5) and by **game number in series** (Fearless pool depletion) | Draft scouting |
| `player_pools` | Per player: champions played (n, WR), pool depth, champions still unlocked at game N of a series | Fearless targeting |
| `team_tendencies` | Per team: side WR, first objective preference, early aggression (kills before 10:00), lead conversion | Macro scouting |
| `champion_profiles` | Per champion × role (the chess "piece"): lane strength (GD15), scaling curve (WR by game-length bucket), level-6 time, item-completion spikes, objective participation, roam/skirmish kill share before 14:00, damage dealt/taken share, gold efficiency (damage per gold), R usage; damage type, range and CC from Data Dragon | Piece traits, comp analysis |
| `power_spikes` | Per champion × role: clock quantiles of level 6, first and second completed item, and the WP bump around each spike (from M1 residuals, filled in P5) | Fight windows |
| `player_dossiers` | Per player: pool depth, comfort picks (n, WR), signature builds, lane aggression (kills/deaths before 10:00), death zones by phase, R timing, roam timing (mid/support), jungle start side and first gank lane | Opponent intelligence |
| `team_identity` | Per team: early vs late game (gold-diff curve shape), lead conversion and comeback rates, objective priority (grubs vs dragon), tempo (first tower, plates), Baron timing, side preference, blind vs counter picking, flex picks | Opponent intelligence |
| `head_to_head` | Per team pair: games, results, picks/bans against each other, objective outcomes | Opponent intelligence |
| `draft_priors` | Per team: P(pick/ban champion X at draft slot k in game n of a series), shrunk to the league average | Opening book |
| `meta_context` | Per patch window: champion presence, pick/ban rate, WR | Context |

| `inventory_by_minute` | Per champion × role (× enemy champion when n ≥ 10) × 30 s: median items owned and share of games | Scrub timeline: items by minute |
| `level_curves` | Per champion × role × 30 s: level p25/p50/p75 (from `player-completed-increaseLevel`) | Scrub timeline: level targets |
| `lane_depth_risk` | Per champion × role × phase (× enemy laner when n allows): death and kill distribution along the lane axis; safe-line depth at 60% cumulative deaths, with n | Scrub timeline: "do not go beyond" |
| `jungler_location_priors` | Per jungler and per team × 30 s (first 15 min): probability by map quadrant, from camp-kill, scuttler and gank positions | Scrub timeline: jungler whereabouts |
| `gank_windows` | Per opponent team × lane × 30 s: P(jungler involved in a kill in that lane within 60 s) | Scrub timeline: gank risk |

Recency: games in the last 10 for a team or player count double (on top of patch weighting).
Scrub-timeline design: `docs/06-scrub-timeline.md`.

## Exit criteria

- All tables built from silver in under 2 minutes.
- Unit tests: shrinkage pulls n=1 matchups toward the prior; quantiles on known synthetic data;
  lift min-support guard; Fearless pool depletion on a synthetic 5-game series.
- Spot checks against the 2026-11-20 timings (grubs first ≥ 6:00, Herald ≥ 15:00, Baron ≥ 23:00).
