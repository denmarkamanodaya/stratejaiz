# P3 · Static data (Data Dragon)

**Dates:** Dec 1–3 (parallel with P2) · **Depends on:** P0 · Allowed: Riot's policy lists Data Dragon as a usable asset (D-31)

## Goal

Exact item costs, stats, build trees and ability text for every patch in the data, joined to GRID names.

## Tasks

1. **Fetch** (`static/ddragon.py`, stdlib `urllib`):
   - `versions.json`.
   - For each game patch present (15.1–16.17), the matching Data Dragon version: `item.json` and
     `champion.json`, plus per-champion `champion/<id>.json` for Q/W/E/R text and cooldowns.
   - Cache under `var/ddragon/<version>/`, fetched once.
2. **Join:** normalise names (NFC, casefold, straight quotes); alias table `static/aliases.py`;
   report unmatched GRID items and champions.
3. **Item classes:** starter, consumable, component, boots, completed (legendary), support line,
   jungle. Classes come from Data Dragon tags, `into`/`from` and gold.
4. **Ability notes:** R cooldown per rank per champion, used by P4 ultimate stats ("R back up at ~X s").
5. **Icons:** Riot assets are allowed (D-44). Cache Data Dragon champion square icons and item icons
   for the patches in use, under `var/ddragon/<version>/img/` (git-ignored, re-fetched by the build),
   for the setup slots and the player/enemy cards.
6. **Fallback if Data Dragon is unreachable at build time:**
   - cost = median money drop at purchase (P1 data);
   - a hand-made class list for the ~60 completed items in the data;
   - no ability text.

## Exit criteria

- 0 unmatched item and champion names across all patches.
- Every one of the 189 GRID item names has a class and a cost.
- Unit tests: name normalisation, alias lookup, class rules on fixture JSON written by hand (not copied Riot files).

## Risks

| Risk | Mitigation |
|---|---|
| Patch has no exact Data Dragon version | Use the nearest earlier version; log it |
| Renamed or removed items across patches | Join per patch, not globally |
