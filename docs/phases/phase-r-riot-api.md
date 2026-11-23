# PR · Riot API enrichment (high-elo solo queue)

**Dates:** crawler built Nov 28 (end of P1); overnight crawls Nov 28–Dec 6; mapped into silver
during P2 (Dec 1–4); used by P4/P5 · **Status:** organisers allow the Riot API, not the GRID API (D-45, D-46)

## Why

The Riot API cannot return pro (tournament) matches, but it returns high-elo ranked solo-queue
matches with fields GRID lacks. We use them as **priors and backfill, always labelled as solo queue,
never mixed silently with pro data**.

| Gap in GRID | What the Riot API (match-v5 + timeline) adds |
|---|---|
| No role field | `teamPosition` per participant (TOP / JUNGLE / MIDDLE / BOTTOM / UTILITY) as ground truth |
| Only ultimate casts | `SKILL_LEVEL_UP` events: full Q/W/E/R skill order |
| No runes or summoner spells | `perks` and summoner spell ids per participant |
| Positions only at events | `participantFrames` every 60 s: position, gold, XP, level, CS for all 10 players |
| Sparse matchups (108 pairs with n ≥ 10) | Thousands of current-patch games per lane matchup |
| Data ends 2026-10-12 | Current patches |

## Tasks

1. **Owner:** create a development API key at developer.riotgames.com, using a Riot account login.
   It expires every 24 h, so the owner regenerates it before each overnight run. It goes in `.env` as
   `RIOT_API_KEY` and is never committed. No live API calls at runtime, so the hosted demo needs no
   production key (Riot portal registration stays open as question 3).
2. **Crawler** (`sources/riot_api.py`, stdlib `urllib` + orjson, no new dependency):
   - `league-v4` Challenger/Grandmaster/Master ladders (solo queue) for **KR and NA** → player
     PUUIDs → `match-v5` ranked match ids for the last two patches → match + timeline.
   - A rate limiter stays inside the development key's limits (20 requests/s, 100 requests/2 min). That is ~1,500 matches/hour, so the target is ~20,000 matches over 2–3 nights.
   - Resumable: a manifest of fetched match ids; retries with backoff on 429/5xx, honouring `Retry-After`.
   - Raw JSON is stored compressed under `var/riot/raw/` (git-ignored).
3. **Bronze/silver mapping:**
   - `riot_*` bronze tables;
   - the silver tables gain a `source` column (`pro` | `soloq`) with the same schemas;
   - per-minute frames come straight from `participantFrames`;
   - extra silver tables: `skill_orders`, `rune_pages`, `summoner_spells`.
4. **Role classifier for pro games (feeds P2):** train a small classifier on solo-queue games (label
   = `teamPosition`) using the same features GRID has (early event positions, camp kills, items, lane
   events). Apply it to pro games as a third signal in role inference v2.
5. **Priors (feeds P4/P5):**
   - pro matchup shrinkage uses the high-elo solo-queue matchup win rate as its prior, instead of the champion's overall win rate;
   - M2/M5 champion embeddings are pre-trained on solo-queue games, then fine-tuned on pro games;
   - `lane_depth_risk` and `jungler_location_priors` get a minute-level solo-queue layer (labelled).
6. **Profiles:** champion profiles add skill order, runes and summoner spells (labelled "high-elo solo queue").

## Policy and honesty

- Riot API data is shown only as **aggregates**. No solo-queue player names, Riot IDs or match lists
  in the UI or exports. This is Riot's "aggregate player stats (no specific players)" approved use.
- Every number shows its source and n, e.g. "pro n = 41 · high-elo n = 2,310". Pro stats lead;
  solo queue is the prior or the fallback.
- No scouting of pro players' solo-queue accounts (de-anonymisation risk under Riot policy).

## Exit criteria

- ≥ 15,000 high-elo matches with timelines for the last two patches, KR + NA.
- Silver `source` column populated; schemas match pro tables; unit tests on the mapping with a hand-written fixture.
- The role classifier reaches ≥ 97% on held-out solo-queue games. Pro role stability improves; recorded in P2.
- Crawl logs show zero unhandled 429 responses.
