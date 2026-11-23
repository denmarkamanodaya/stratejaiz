# P1 · Ingest → bronze

**Dates:** Nov 24–28 · **Depends on:** P0

## Goal

Every LoL feed read once and reduced to narrow, typed bronze tables, correct to the box score.

## Tasks

1. **`MatchSource` protocol** (`sources/base.py`):
   - `list_series()` and `iter_envelopes(series_id)`.
   - `LocalFeedSource` reads `lol/series.csv` and streams with `compression.zstd` + `orjson`. It
     never decompresses to disk.
2. **Envelope → rows** (`ingest/`):
   - Current game = last `series-started-game.target.id`. Drop any game id later rolled back by
     `series-!started-game`.
   - Clock = `seriesState.games[-1].clock.currentSeconds`, carried forward when no snapshot is present.
   - Apply reversals: `player-!purchased-item` cancels the matching earlier purchase (same player + item, latest first).
   - Build the item id→name map from inventory snapshots.
   - Base positions: tag rows whose position is within the fountain area (`model/zones.py`), so later layers can exclude them.
3. **Bronze tables** (schemas in `docs/02-architecture.md`): `events`, `player_snapshots`, `draft`,
   `final_box`. One Parquet file per series under `var/bronze/<table>/`.
4. **Parallelism:** `ProcessPoolExecutor(max_workers=4)` (keeps the Mac cool). Resumable through
   `var/manifest.json` (series id → source file size + mtime + row counts).
5. **Riot crawler (phase PR, Nov 28):** build `sources/riot_api.py` and start the first overnight crawl
   (the owner supplies a fresh development key). Details in `phase-r-riot-api.md`.
6. **Reconciliation tests** (`engine/tests/test_ingest_*`):
   - Synthetic envelopes cover rollback, undo and clock carry-forward.
   - An integration test runs when `STL_DATA_DIR` exists.

## Exit criteria

- 745 series ingested; 1,739 games, matching `meta/games.csv` (finished LoL games).
- Replayed final K/D/A per player = last `seriesState` for 100% of players.
- Exactly one winner per game, matching `meta/games.csv`.
- The 6-player team-games (5 found) are explained (substitution or data error) and handled.
- Full build under 10 minutes on the owner's Mac; a re-run with no changes takes under 10 seconds.

## Risks

| Risk | Mitigation |
|---|---|
| Large snapshots make parsing slow | Read only the needed paths; orjson; per-series files |
| Feed gaps (missing game, no `team-won-series`) | Results from per-game state; gaps listed in a build report |
