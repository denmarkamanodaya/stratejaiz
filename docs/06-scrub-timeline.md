# 06 · Scrub timeline (the main Match Prep view)

The owner's ask, 2026-11-21: a timeline the coach can scrub. At any minute it shows what each of our
players should have and do, and where not to go, computed from data for this exact matchup. Not a
static script.

> Example: scrub to **3:00**. Player A on champion A should have Doran's Blade + 1 potion left, be level 3, and hold
> ~1,200 gold earned. They should not push past the marked line in top lane, because this opponent's
> jungler is usually on that side at 3:00–3:30 (n = 41) and most of champion A's early deaths in this
> matchup happen past that line.

## How it works

1. The coach sets both teams and both comps; Match Prep computes **frames every 30 s from 0:00 to 35:00**.
2. The API returns all 71 frames at once (about 300–600 KB). Scrubbing is then instant in the browser,
   with no request per scrub.
3. Changing any input (team, champion, role, patch window, game number) recomputes the frames
   (debounced 150 ms, stale request cancelled).
4. **Decision points** (every 3 minutes, plus objective spawns and spike moments) carry planner
   options. These are fetched on demand when the scrubber lands near one, then cached, because each
   planner call costs up to 300 ms.

## Frame contents (per 30 s, time t)

| Field | For | Computed from | Gold table (P4) |
|---|---|---|---|
| Expected inventory | Each of our 5 players | Median items owned at t by champion × role (vs this enemy if n ≥ 10, otherwise vs anyone), with the share of games | `inventory_by_minute` |
| Gold and level targets | Each player, both teams | p25/p50/p75 `total_gold` and level at t per champion × role; our target vs their expected | `gold_curves`, `level_curves` |
| Item-clock status | Each of our players | Next completed item, typical buy time, gold still needed | `item_timing` + Data Dragon cost |
| Safe line ("do not go beyond") | Each laner | Along the lane axis: the depth past which this champion's deaths in this phase (and matchup, if n allows) concentrate. The line is placed where cumulative deaths pass 60%, and shown with n | `lane_depth_risk` |
| Enemy jungler whereabouts | Map | Probability by map quadrant at t, from this jungler's (or team's) camp-kill and gank positions by time | `jungler_location_priors` |
| Gank risk per lane | Each laner | P(enemy jungler involved in a kill in lane L within t…t+60 s), from this opponent's history | `gank_windows` |
| Threat zones | Map | Kernel density of where this opponent's champions got kills in this phase (500-unit hexbins); our own death zones vs their comp | `heatmaps` |
| Spike markers | Event track | Enemy and our level-6 and item spikes (quantiles), shown as bands | `power_spikes` |
| Objective markers | Event track | Spawn windows and this opponent's typical take times (grubs, dragon, Herald, Baron) | `objective_windows`, `team_identity` |
| Enemy expectations | Enemy cards | What each enemy champion/player typically does around t: roam timing, recall timing, first-blood involvement, R usage | `player_dossiers`, `ult_usage` |
| Options | At decision points | Planner best line + alternatives with ΔWP, n, trade-offs (`04-chess-engine.md`) | Planner (P6) |
| Win probability | Header | M5 at t for an even game; updates with the State overrides | M5 |

**State overrides** (replaces the separate State Explorer screen): at any t the coach can set
"we are +1,500 gold", "first dragon lost" or "top died". Frames from t onward are recomputed from that
state, using M3 neighbours and the planner. From t onward the win chance is the share of the 50
nearest pro states (M3) whose team went on to win, shown with n (D-98): one fixed set of games, so it
stays the same at every later minute.

## Review mode

The same layout replays an ingested game: the WP curve on the event track, turning-point markers,
and player cards showing ahead/behind vs expected plus safe-line breaches. A "Next game" button
opens Match Prep for game N+1 with the Fearless locks applied (`07-adhoc-ingest-and-review.md`).

## Map (original schematic, as approved)

Riot assets are allowed (D-44), but the approved design uses our own schematic, which keeps the
layers readable. Champion icons may replace the role letters on the player markers.

- An SVG drawn by us in Summoner's Rift coordinates (0–15,000), in the light theme:
  - square board, three lane lines, river diagonal, four jungle quadrants, two bases, objective pits as simple shapes;
  - defined once in `model/zones.py` and exported to the web as JSON (one source).
- Layers, each toggleable:
  - our player markers at the typical position for t (median event position for that champion × role × phase);
  - safe lines per lane;
  - enemy jungler probability shading by quadrant;
  - threat-zone hexbins;
  - objective pits with spawn countdowns.
- Positions are from events (kills, level-ups, objectives), not continuous tracking. The legend says so.

## Wording (options, not orders)

Every guidance line is phrased as evidence, with n. For example: "72% of champion A's deaths at
3–6 min in this matchup happened past this line (n = 58)", not "don't go there". Riot policy and D-33
apply. Low-data fields show `low data` and fall back to role-level data, flagged as such.

## Performance

| Step | Budget |
|---|---|
| 71 frames for both comps (table lookups + KDE from precomputed hexbins) | < 300 ms |
| One decision point (planner) | < 300 ms, cached per (inputs, t) |
| Scrub in the browser | Instant (no request) |
| Payload | < 1 MB (aggregates only) |
