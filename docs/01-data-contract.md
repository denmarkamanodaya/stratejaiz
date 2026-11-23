# 01 · Data contract

What we read from the GRID feeds, what is verified, what is missing and how each gap is filled.
Facts are from 2026-11-20 (25 sampled LoL feeds + all of `meta/`); see `LEARNING.md`.

## Source

- Repo: `$STL_DATA_DIR` (default `../stl-hackathon-2026-grid-starter`), read-only.
- Index: `lol/series.csv` (745 series). `meta/*.csv`: `games` (1,739 LoL games; patch, sides,
  winner), `rosters` (player + champion per game), `players`, `teams`, `tournaments`, `characters`.
- Feeds: `lol/events_{seriesId}_grid.jsonl.zst`, one series per file, 355 MB compressed in total.
  - Format: one envelope per line, ordered by `sequenceNumber`.
  - Envelope keys: `occurredAt`, `seriesId`, `events[]`.
  - Event keys: `type`, `actor`, `target`, `seriesState` (full snapshot), `seriesStateDelta`.
  - Invariant: `type == "{actor.type}-{action}-{target.type}"`.

## Fields we rely on

| Need | Where | Notes |
|---|---|---|
| Current game id | `series-started-game` → `target.id` | `actor.state.game.id` is a player object id; never use it as the game id |
| Rolled-back game | `series-!started-game` → `target.id` | Drop all events for that game id |
| In-game clock | `seriesState.games[-1].clock.currentSeconds` | Pause-safe; carry the last value forward when no snapshot is present |
| Draft | `team-picked-character`, `team-banned-character`; `games[].draftActions` (`sequenceNumber`, `type`, `drafter.id`, `draftable.name`) | Ordered picks and bans |
| Champion per player | player `character.name` in the snapshot; `meta/rosters.csv` | Join on player id + game id |
| Purchases | `player-purchased-item` (target id); `player-!purchased-item` (undo); `player-sold-item` | Item name from the inventory snapshot id→name map |
| Gold | player `money`, `netWorth`, `totalMoneyEarned` | At every player event |
| Experience | player `experiencePoints`; `player-completed-increaseLevel` | Level = count of level-ups + 1 |
| Kills | `player-killed-player` (actor = killer, target = victim) | Positions on both states |
| Position | player `position {x, y}` in Summoner's Rift units; `map.bounds` 0..15000 × −300..14700 | Only at events; purchase events report the fountain |
| Objectives | `player-completed-slay{Dragon type,VoidGrub,RiftHerald,Baron,ElderDragon}`, `player-completed-destroyTower`, `player-completed-destroyTurretPlate{Top,Mid,Bot}{1,2,3}`, `player-destroyed-fortifier` | Lane appears in plate event names |
| Jungle camps | `player-killed-BTierNPC`, `player-killed-ATierNPC`, `player-completed-slayRiftScuttler{Top,Bot}` | Jungler detection, first-clear path |
| Ultimates | `player-used-ability`, target `<champion>-r` | Only R is logged |
| Result | `team-won-game`; `meta/games.csv` `winner_team_id` | Prefer the per-game state (feed gaps exist) |
| Level timings | `player-completed-increaseLevel` per player with clock | Level-6 spike time |
| End-of-game player stats | final snapshot: `damageDealt`, `damageTaken`, `visionScore`, `unitKills` (minion, neutralMinion, ward) | Final values only. `damageDealtSources`/`damageDealtTargets` are empty, so damage type comes from Data Dragon |

## Gaps and how we fill them

| Gap | Fill | Phase |
|---|---|---|
| No role | Inference: jungle (early camp kills), support (support-item line), lanes (plate events + early position + champion prior) | P2 |
| No item cost, stats or build tree | Data Dragon `item.json` per patch; fallback: derived cost (money drop) + hand list | P3 |
| No Q/W/E skill order, summoner spells or runes | Not recoverable. Ability text and cooldowns from Data Dragon `champion/*.json` | P3 |
| No continuous movement | Event-position heatmaps; framed as "where fights happen", not paths | P4 |
| No matches after 2026-10-12 | GRID API not allowed (D-45). Current-patch context from Riot API high-elo solo queue, labelled as such | PR |
| No Q/W/E skill order, runes, summoner spells; no true role | Riot API match-v5 (`perks`, summoner spells, `teamPosition`) + timeline (`SKILL_LEVEL_UP`, `participantFrames` every 60 s) for high-elo solo queue; priors only, never presented as pro data | PR |

## Data Dragon join

- Version: game `patch` "15.17" → the latest Data Dragon version `15.17.x` from `versions.json`.
- Names: normalise GRID item names (NFC, casefold, straight quotes) and join to Data Dragon `name`.
  Exceptions go in one alias table (`static/aliases.py`). Exit criterion: 0 unmatched.
- Champions: join on name with the same normalisation (for example `Kai'Sa`, `K'Sante`, `Xin Zhao`).

## Reconciliation invariants (tests in P1/P2)

1. Game count after ingest = 1,739 (`meta/games.csv`, LoL rows, finished).
2. Per player, final kills/deaths/assists from replayed events = last `seriesState` values.
3. Purchases minus undos = the inventory-consistent purchase list (spot-checked on 5 games).
4. Exactly one winner per game; it matches `meta/games.csv`.
5. Every team-game has 5 participants and 5 distinct inferred roles.
