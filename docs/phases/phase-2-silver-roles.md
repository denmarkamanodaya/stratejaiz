# P2 · Silver tables + role inference

**Dates:** Nov 29–Dec 5 · **Depends on:** P1

## Goal

Clean, game-level tables with a trustworthy role for every participant, plus the series draft
state Fearless needs.

## Tasks

1. **Tables** (Polars, `model/`):
   - `games`, `participants`, `purchases` (net of undos and sells), `objectives` (lane parsed from plate/tower event names), `kills` (with `zone`).
   - `frames`: per player per 30 s via `join_asof` on clock.
   - `team_frames`: per team per 30 s, with cumulative objectives and active Baron/Elder buffs.
   - `series_draft`: per series × game number. Holds picks/bans in order, plus the **Fearless lock
     set** (every champion either team played in earlier games of the series).
2. **Zones** (`model/zones.py`): Summoner's Rift polygons, defined once (lanes, rivers, 4 jungle
   quadrants, 2 bases). `kills.zone` and base filtering use them.
3. **Role inference v2** (`model/roles.py`):
   1. Jungle = most jungle-camp kills (B/A-tier NPC, scuttler) before 10:00.
   2. Support = buyer of the support-item line (`World Atlas` and its upgrades; full list from P3, a hand list until then).
   3. Top/mid/bot = best of the 6 assignments of the remaining 3 players, scoring the sum of:
      - lane of early plate/tower events by that player (strongest signal);
      - early position likelihood per lane (2:00–14:00, base excluded);
      - champion-role prior.
   4. Champion-role prior starts uniform and is re-estimated from step 3's confident assignments,
      then step 3 repeats (2 iterations, EM-style).
   5. Add the solo-queue-trained role classifier (phase PR) as a further score term once its crawl lands.
   6. Store `role_conf` (margin between the best and second-best assignment).
4. **Fearless validation:** confirm the 2026-11-20 finding that no champion repeats within a series
   (569 multi-game series, both teams). Record the result in LEARNING.md.

## Exit criteria

- Every team-game has 5 distinct roles.
- Each player's main-role share ≥ 95% (baseline today: ~82% for lanes).
- 20 random games hand-checked against known player roles; ≥ 19/20 fully correct.
- `series_draft` lock sets match the replayed drafts for 100% of series.
- Unit tests: role assignment on synthetic games; zone lookup; as-of frame join.

## Risks

| Risk | Mitigation |
|---|---|
| Lane swaps fool the position signal | Plate events + champion prior outweigh early positions |
| Flex picks (one champion played in two roles) | Prior is per champion × role, not per champion |
