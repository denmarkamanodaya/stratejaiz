# Analytics audit: formulas and computations

**Date:** 2026-11-24
**State audited:** v3.1.0 (`1d99cd3`), local app at http://localhost:8000
**Status:** findings reviewed by the owner, who approved the recommended answers. Every finding is fixed in v3.2.0 (see *Resolution* at the end).

## Scope and method

- **Code read:** every place a number is computed.
  - **Ingest → silver:** `ingest/`, `model/`.
  - **Gold stats:** `stats/`.
  - **Advice layer:** `advise/`, `settings.py`.
  - **Models and planner:** `ml/`, `planner/` (sanity level).
  - **Web:** browser math in `web/src/lib/*.ts` and the screens that compute numbers themselves.
- **Who did what:** three read-only reviewers drafted candidate findings. The lead then checked
  every finding against the code before writing it down. The *Checked* column says how:
  - **re-run:** reproduced with a query or script;
  - **code:** confirmed by reading the cited lines;
  - **reviewer:** the reviewer's query only, not re-run by the lead.
- **Hand-checks:** throwaway scripts streamed the raw GRID feeds and `meta/*.csv` straight from
  the data repo and compared the results with the API on :8000.
- **Severity:**
  - **High:** a wrong number or a crash on screen.
  - **Medium:** misleading in some cases, or the wrong scope or baseline.
  - **Low:** rounding, wording, unused code.
  - **Info:** a definition to confirm.
- **Data rule:** this file holds aggregates only, no raw rows (repo rules 1 and 10).

## Summary

**Verified correct.** These match the raw GRID data exactly (hand-checks below):

- team and side records;
- first dragon and first Baron rates;
- kills and deaths per game;
- dragon element shares, with their n;
- champion pick, ban, presence and win rates. These match within the 4 games the pipeline
  excludes on purpose: 2 bad clock, 1 bad roster, 1 under 10 minutes.

These recompute exactly from the API's own inputs:

- the usage score;
- the draft win-chance arithmetic.

Correct by code reading:

- **Statistical helpers:** Wilson interval, Benjamini-Hochberg step-up, empirical-Bayes K,
  Poisson test, shrinkage.
- **Pipeline integrity:**
  - KDA replay against the final box score;
  - plates not double-counted;
  - the generic `slayDragon` event left out (it would double-count drakes);
  - the holdout split by series;
  - no future data in model features;
  - the 3-minute-ahead labels aligned to the right rows;
  - the reported M1 metrics (3.1% better log loss than the baseline) reproduce.

**Needs fixing:**

| Severity | Count |
|---|---|
| High | 9 |
| Medium | 13 |
| Low | 15 |
| Info | 14 |

The High items group into four themes:

1. **The draft win chance counts the side twice.** It also uses the wrong pick order for 54% of
   2026 drafts.
2. **Some scouting cards crash or use the wrong n.**
3. **Red-side map data is mirrored the wrong way** for Herald drops.
4. **Two pipelines produce wrong values:**
   - item ownership over time goes above 100%;
   - planner Δ win on what-if states is measured from the wrong starting point.

Patch weighting showing raw n (H9) is High, but it partly depends on owner decision D-74.

## Hand-checks: raw GRID data vs the app

| # | Metric | Raw GRID (independent script) | App / API | Result |
|---|---|---|---|---|
| 1 | Fnatic record and sides (meta/games.csv) | 66/120 · blue 30/50 · red 36/70 | 66/120 · 30/50 · 36/70 | ✅ exact |
| 1 | Cloud9 Kia record and sides | 90/142 · 50/69 · 40/73 | same | ✅ exact |
| 1 | T1 record and sides | 72/114 · 36/54 · 36/60 | same | ✅ exact |
| 2 | Xin Zhao pick / ban / presence / win | 501 / 186 picks-bans · 28.8% · 10.7% · 39.6% · 50.9% (n games 1,737) | 498 / 186 · 28.7% · 10.7% · 39.4% · 50.8% (n 1,735) | ✅ within the 4 excluded games |
| 2 | Rumble, Azir, Kalista, Ezreal (same) | differences of 0–2 picks or bans | — | ✅ same cause |
| 3 | First dragon / first Baron rate (Fnatic, Cloud9 Kia, T1, Gen.G) | e.g. Fnatic 45.0% / 43.3% | 45.0% / 43.3% | ✅ exact, all four |
| 3 | Kills / deaths per game (same four) | e.g. Fnatic 14.46 / 13.17 (final box score) | 14.46 / 13.17 | ✅ exact, all four |
| 3 | Dragon element share and n (4 teams × 6 elements) | e.g. Fnatic Mountain 59% of 115 | 59% · n 115 | ✅ exact, all 24 |
| 4 | Usage score (15 rows, Fnatic) | recomputed from rows and Settings | API scores | ✅ 0 mismatches |
| 4 | Draft win chance (Cloud9 Kia blue vs Fnatic, 3 counted lanes) | start 0.5252 + mean lane edge = 0.5391 | 0.5391 | ✅ arithmetic exact (definition: see H1) |
| 5 | Atakhan kills (all feeds) | 1,268 kills across 3 forms | silver keeps 528 | ❌ see L1 |
| 6 | Who drafts first, season 16 (all feeds) | red bans first 247/450, picks first 243/450 | coach assumes blue | ❌ see H5 |

**Not hand-checked from raw:** GD@15 (it needs a full replay of the partial game state). Code
reading confirms it uses summed `totalMoneyEarned` at the last 10 s snapshot at or before 15:00.

## Findings

### High

| ID | Metric | file:line | Current formula | Issue | Suggested fix | Checked |
|---|---|---|---|---|---|---|
| H1 | Draft win chance (ring, coach, game-plan verdict) | `advise/draft_analysis.py:430,440`; `advise/match.py:119`; `advise/game_plan.py:643`; browser copy `web/src/lib/formulas.ts:42-45` | start + mean over counted lanes of (p_lane − 0.5) | The side advantage is counted twice. `start` already holds the side start, and so does each lane's p:<br>• the M2 intercept carries the side (`ml/matchup.py:5`);<br>• the lane prior adds `side_edge` (`advise/lane_estimate.py:107-108`).<br>A mirror lane (same champion both sides) reads **52.7% for blue and 47.3% for red**, so five mirror lanes on blue show ~55.3% instead of ~52.5%.<br>The same cause skews the 0.52 coverage threshold (`draft_analysis.py:390`: every even blue lane is "covered"), push/survive 0.53/0.47 (`game_plan.py:105`), "favoured/behind" at 0.5 and `LANE_EDGE` 0.53 (`draft_story.py:245,260,369`). | Measure each lane against the side's neutral lane: edge = p_lane − p_even(side), where p_even = σ(M2 intercept) for blue and 1 − that for red (or remove the side from M2 and from the prior). Apply all lane thresholds to that edge. See Q1. | re-run |
| H2 | Opponent insights and game plan for small teams | `advise/insights.py:189-218` (`round(None)` via `pct`); `advise/game_plan.py:293-294` (`float(None)`) | identity cards built from `lead_conversion` / `comeback_rate` without a None check | **Crash (TypeError)** for 3 teams whose rate is null (1, 4 and 6 games): Zeu5 Esports, Fuego, TBD-1. Scouting them fails. | Skip identity cards when a rate is None; guard `_conditions`. | re-run |
| H3 | Snowball / Comeback cards (and thesis, game-plan conditions, Orgs KPI n) | `advise/insights.py:189,207,218`; `advise/draft_analysis.py:176-192`; `advise/game_plan.py:290-296`; `advise/orgs.py:153`; rate from `stats/teams.py:152-153` | rate = lead15_wins / lead15_games; card n = all games | The n shown, the Wilson interval, the clear/maybe test and the low-data flag all use **all games**, but the rate's denominator is games led (or trailed) by 2k at 15:00. Median team: 85 games, 12 led, 10 trailed. 54 of 84 cards show "clear" (14 with the true n); 32 escape the n < 10 flag. | Export `lead15_games` / `behind15_games` and use them as n and trials. | code + reviewer |
| H4 | Draft coach "drift / rare pick" | `advise/draft_coach.py:384-395`, `_their_usual` at `:173-190` (`PER_ROLE = 3`) | share looked up only among the role's top 3 by usage score | A pick outside the top 3 gets share 0% and games 0 and is flagged rare. Example: Fnatic top K'Sante is 14 of 120 games (12%) but reads as 0%. 13 such picks across 6 big teams; 147 of 559 regular picks (≥ 10%) league-wide. | Look the share up in the team's full role record (`usage` scored rows). | re-run |
| H5 | Draft order in the coach (B1 / R1 …) | `advise/draft_coach.py:36-37` (`BLUE_ORDER`, `STEP_LABEL`) | blue always bans and picks first | In season 16, side and first pick are separate: **red makes the first pick in 243 of 450 games (54%)**; in season 15 blue always did. For a 2026 draft where red picks first, the coach's turn order, step labels and phase-aware cards are wrong. | Make "who picks first" an input (default: blue). See Q4. | re-run (raw feeds) |
| H6 | Items owned at each minute (scrub timeline, Play the plan item rails) | `stats/curves.py:133-155` (numerator), `:161-165` (denominator); read by `advise/timeline.py:80-93` | owned = bought ≤ t and not sold (no game-length filter) ÷ games still running at t | Finished games stay in the numerator but leave the denominator. **10,531 rows have a share above 100% (max 4,228)** in `inventory_by_minute` and 29,758 in `_vs`. From about 22:00, late-game item shares are inflated. | Join game length first and filter `owned` to `duration_s >= t`. | re-run |
| H7 | Red-side Herald drop lane and its conversion | `stats/dragons.py:140-146` (lane), `:158-171` (conversion) | red: (x, y) → (MAP_MAX − x, MAP_MAX − y) (point reflection) | Point reflection swaps top and bot. Red drops that were physically top (69) are labelled bot, and bot (62) labelled top. Conversion then compares the swapped label with the **physical** lane of the plate that fell, so red top/bot conversion reads ~13% instead of ~85% (blue: 89%). The project's own `stats/maps.py:86-89 mirror_to_blue` keeps lanes. | Use `mirror_to_blue` for lane labels, and compare conversion against the physical lane. See Q3. | re-run (labels); reviewer (conversion %) |
| H8 | Planner Δ win and "win after" on what-if states | `planner/options.py:44-51`; `planner/transition.py:47`; `planner/search.py:113-123` | value(a) = DR mean of the **neighbours'** win chance 3 min later; Δ = value − M1(query state) | Δ includes the gap between the neighbours' own win chance and the query state's. Default even states: ≤ 1.2 pts (fine). What-ifs:<br>• "−1,500 gold at 15:00": now 32.2%, neighbours 49.5%, gap +17.4 pts; dragon shows +19.3.<br>• "+1,500": now 71.4%, neighbours 57.6%; dragon shows **−9.5 pts**. | Run DR on the change (y_i − wp_i) and report now + V_Δ. Make the M6 transition a delta. Flag options when the neighbours are far from the query state. See Q5. | re-run |
| H9 | Patch-weighted estimates shown with raw n (matchup `wr_shrunk`, its interval, gd10/gd15, baselines, item lift, team rates) | `stats/core.py:58-74` (`weighted`), `:77-79`; `stats/lane.py:68,150-160,218`; consumers e.g. `advise/draft_coach.py:61-85` | shrink on `wins_eff` / `n_eff` (half-life 3 patches from 16.17); show raw n and low-data on raw n | Season 15 is 1,283 of 1,733 games but carries **1.9% of the weight**; the effective sample is ~160 games. Shrunk rates collapse to the prior while n shows the full count. 178 of 498 matchups with n ≥ 10 point the opposite way from their raw record. D-123 already moved synergy to raw counts for this reason. | Owner decision (D-74 was accepted): either shrink on raw counts as synergy does, or show n_eff and base low-data on it. See Q2. | re-run (weights); reviewer (178/498) |

### Medium

| ID | Metric | file:line | Current formula | Issue | Suggested fix | Checked |
|---|---|---|---|---|---|---|
| M1 | Game shape curve, GD@25 point | `stats/teams.py:99` (`fill_null(0)` on all Int64), `:108-109`, `:191` | gd columns filled with 0 | 52 games ended before 25:00, but they count as gold diff 0 at 25:00 (and in `n_gd25`), often stomps pulled to even. Team means shift by up to 1,325 gold. | Leave the `gd*` columns out of `fill_null`. | re-run (52 games); reviewer (shift) |
| M2 | Median level and median items owned ("lvl X.X") | `stats/core.py:126` (`hist_quantiles`); `stats/curves.py:57,191-193`; shown via `advise/timeline.py` and `PowerBar.tsx:25,66` | linear interpolation inside a bin of width 1 | Right for continuous values, but +0.5 too high for whole numbers: at 0:00 every player is level 1, yet p50 = 1.5 for every champion. | For whole-number bins return the bin itself (or subtract 0.5 × width). | re-run |
| M3 | Snowball / Comeback league baseline | `advise/insights.py:186-187` | unweighted mean of team rates | Tiny-sample teams count as much as big ones: lead conversion 0.809 vs pooled 0.860. | Use the pooled rate (Σ wins / Σ games). | code + reviewer |
| M4 | Comfort-pick card interval and clear/maybe | `advise/insights.py:170` → `advise/certainty.py:108-110` | Wilson interval and test on `shrunk_wr` | A 95% interval around an already-shrunk rate isn't a 95% interval of anything, but the UI prints it as one. 19 of 67 cards flip clear/maybe compared with the raw rate. | Interval and test on raw wins/picks; keep the shrunk value for score and display. | code + reviewer |
| M5 | "Other teams" marker on Ban option and Their comfort | `advise/draft_story.py:144,285` | baseline = raw wr − edge (edge = shrunk − base) | The marker lands at base + (raw − shrunk), not at the other teams' rate. Example: 8/10, base 50%, K 10 → marker 65% instead of 50%. | Use `base_wr` directly. | code |
| M6 | Dragon card wording | `advise/insights.py:249-253`; `advise/thesis.py:20-21` | "fight for" if share ≥ 50%, else "give up" | Contradicts the Dragons panel, which uses the Settings thresholds (60% / 40%). 154 cards in the 40–60% band say "fight for" or "give up". | Use `ctx.settings.dragons` and neutral wording in between. | code + reviewer |
| M7 | Thesis "skip Herald" | `advise/thesis.py:22-23`; card from `advise/insights.py:271-290` | below the league share in one lane → "skip Herald" | The card is one lane's share of their drops. Being low in one lane doesn't mean they skip Herald (3 of 37 theses). | Phrase it per lane, or drop the "below" phrase. | code + reviewer |
| M8 | Per-pick change in the draft coach | `advise/draft_coach.py:210-238`; `advise/draft_analysis.py:430`; `StratejaizDraft.tsx:193` | Δ = chance after − chance before, with the chance built on the **mean** lane edge | A favoured pick can show a negative change. Example: a +2-pt lane added next to a +8-pt lane shows −3.0 pts. | Depends on Q1 (sum or log-odds sum of lane edges, or show each pick's own edge). | code + reviewer |
| M9 | Their ban share vs the league ban share | `advise/draft_story.py:166-186` | theirs from the patch-filtered book; league from all patches | With a patch filter, the two shares cover different windows. | Filter the league share by the same patch. | code |
| M10 | Story curve "chain" wording | `web/src/lib/story.ts:78-84`; copy in `OptionExplain.tsx:65`, the Settings formula library and `StoryChart` | each phase restarts from its own even (or what-if) state at 6:00 / 15:00 / 26:00 | The copy says the next decision starts from the last and the final % is a chain of moves. The curve actually drops back to ~52.5% at 15:00 and 26:00, so "our plan 96%" at 35:00 reflects the late phase only. | Chain the phases (carry the end state) or break the line per phase, and fix the copy. See Q6. | code |
| M11 | Swings trigger labels | `web/src/lib/plan.ts:20-29`; data `ml/actions.py:137-153` (lane = kill's map zone) | "If our top laner dies before 10:00" | The data counts any of our deaths in the top-lane **zone**. The top laner is the victim in only 54% of those (mid 77%, bot 72%); executes are dropped by the join. | Relabel ("a death in top lane before 10:00") or key on the player's role. See Q7. | code + reviewer |
| M12 | Markdown export option line | `api/exports.py:46-48` | Δ printed next to `ci90` of the absolute value | Reads "+9.4% (90% 57%–63%)": the change and the interval are on different scales. | Print ci90 − now, as the drawers do. | code |
| M13 | Red-side ward and fight hexes | `stats/vision.py:49-50,56`; `stats/fights.py:163-164`; `advise/vision.py:46,132`; `advise/fights.py:121` | point reflection for red | Same mirror as H7: red top-side wards and fights pool with blue bot-side ones, while fight spots (`maps.py`) keep lanes. Consistent inside each table; inconsistent across them. | One convention: `mirror_to_blue`. See Q3. | code |

### Low

| ID | Metric | file:line | Issue | Suggested fix | Checked |
|---|---|---|---|---|---|
| L1 | Atakhan objectives | `model/silver.py:25` | The pattern `(Voracious\|Ruinous)` misses `slayThornboundAtakhan`: **740 of 1,268 kills (58%)** are dropped. It feeds the epic "near a fight" share (`stats/objectives.py:13`) and `profiles.py:19`; no screen shows Atakhan directly. | Add `Thornbound`. | re-run (raw) |
| L2 | Lane basis games | `advise/lane_estimate.py:113` | basis = n + min(form games) while the weight W is capped, so the basis shown (and the plan card's confidence) is inflated. "Counted" is unaffected. | basis = n + W. | code |
| L3 | "What changed" interval | `advise/changes.py:36-41` | A Wald interval breaks at 0% / 100% and small n. | Newcombe (Wilson) or Agresti-Caffo. | code |
| L4 | Item clock "behind" status | `advise/items.py:25-27` vs `:47` | The filter keeps p50 ≥ clock − 60, so "behind" (clock > p50 + 60) can never fire. API only; no screen uses it. | Fix the filter or drop the status. | code |
| L5 | Usage / team-record shrink prior with a patch filter | `advise/usage.py:57`; `advise/team_champions.py:29-40` | The prior is the champion's raw base rate on that patch; 1 game gives a prior of 0 or 1. | Use a shrunk, role-specific base. | reviewer |
| L6 | Units: points labelled "%" | `web/src/lib/format.ts:5` (`signedPct` for dwp), `story.ts:29-38`, `StoryChart.tsx`, `StoryPage.tsx:46-47`; `advise/insights.py:473,488`; `api/exports.py:42,47` | The same Δ win is "+9.4%" in some places and "+9.4 pts" in others. | One "pts" formatter for differences. | code |
| L7 | Power-spike windows | `planner/spikes.py:14-23` | n and low_data are dropped and every p50 weighs 1. 57% of rows are low data (median n 6). | Carry n and low_data; weight or flag them. | code + reviewer |
| L8 | `clock()` can print "1:60" | `web/src/lib/format.ts:2` | floor(minutes) with round(seconds); fractional glide times hit it. | Round seconds first. | code |
| L9 | Settings lane calculator vs engine | `web/src/lib/formulas.ts:16-19` vs `advise/lane_estimate.py:53-59,113` | The "counts" rule and the n + W = 0 case differ from the engine, and "answers theirs" ignores "counted". | Mirror the engine. | code |
| L10 | DR bootstrap interval | `planner/evaluate.py:57-69` | q and π are held fixed while resampling series, so the intervals are narrower than "resampling whole series" implies. | Refit q inside the bootstrap, or say what the interval covers. | reviewer |
| L11 | Game-shape crossover | `web/src/components/match/StoryUpgrades.tsx:43` (`?? 0`) | A missing minute is treated as 0, which can create a false crossover. | Skip missing minutes. | code |
| L12 | Chart ranges | `StratejaizDraft.tsx:211-213` (0.47–0.61, no clamp); `StoryChart.tsx` (clamp 0.3–0.9) | Real values (a start of 0.65, plan lines of 0.92–0.96) plot outside or are clipped; tooltips show the true value. | Range from the data. | code |
| L13 | player_name in group keys | `stats/draft.py:149,160`; `stats/profiles.py:168,249`; `stats/maps.py:188,203` | Renamed players split into two rows (3 players, 26 duplicate pool rows); pool depth is undercounted. | Group by id; attach the latest name. | reviewer |
| L14 | Level-6 spike clock | `stats/curves.py:212-216` | Rounded up to the next 30 s tick (~15 s late on average). | Use the 5th level-up event clock. | reviewer |
| L15 | Unused constants | `advise/dragons.py:20-21` | `FIGHT_FOR` / `GIVE_UP` are left over after the D-152 settings move (tests still import them). | Remove once the tests read Settings. | code |

### Info (definitions to confirm)

| ID | Topic | file:line | Note |
|---|---|---|---|
| I1 | "Win after" near the end of the game | `ml/actions.py:77-88` | 9.0% of rows have no frame 3 minutes later; all are at the real game end, and the label falls back to the 0/1 result. Unbiased, but the copy says "win chance 3 min later". |
| I2 | Swings follow-up shares | `ml/actions.py` trigger tables; `IfThenTree.tsx` leaf text | The shares overlap (they sum to 1.45–2.12 per trigger) and count trigger moments, but the leaf says "x% of games". |
| I3 | Heroes "most played" significance | `advise/hero_insights.py:74-92,255-256` | The max share is tested against an even spread, so it's almost always "clear" (a selection effect). |
| I4 | Within-game clustering | certainty on drakes and fights | Drakes and fights in one game aren't independent trials, so intervals are a bit narrow. |
| I5 | Objective first-take low-data flag | `stats/objectives.py:85,91` | low_data uses the count of first takes, not team games. |
| I6 | first_epic_* meaning | `stats/teams.py:78-84,154-155` | Means "which epic the team took first", not "took the game's first epic". |
| I7 | baron_first denominator | `stats/fights.py:110-125` | Counts only games where a Baron died; the label should say so. |
| I8 | Damage share | `stats/profiles.py:76-78` | GRID `damageDealt` includes minions and structures; label it "total damage". |
| I9 | Kill participation | `stats/bench.py:29,32` | Pooled Σ(K+A) / Σ team kills, not a mean of per-game values. |
| I10 | Jungler location | `stats/maps.py:268-271` | Probability kept for unseen zones, so observed rows sum to < 1. |
| I11 | Team style split | `stats/styles.py:30,53` | "Fast" = strictly above the median, so ties go to "slow". |
| I12 | Planner value of a mean state | `planner/search.py:113-119` | M1 of the mean next state, not the mean of M1 (binary features averaged into fractions). |
| I13 | Doc drift | `docs/03-models.md` | It says M1/M2 use patch-decay weights and CalibratedClassifierCV, M4 uses k = 50, and DR Q = "M1 after M6". Code: no decay, manual isotonic, k = 300, Q = a per-action linear fit on logit(M1 now). |
| I14 | Win paths "best" | `advise/win_paths.py:63` | Ranked by win chance once the route lands, ignoring how often each route happens. |

## Questions for the owner

1. **Draft win chance.**
   - Should the side count once, with each lane measured against the side's neutral lane (H1)?
   - Should lanes combine as a mean, a sum, or a log-odds sum? With a mean, a favoured pick can
     lower the chance (M8).
2. **Patch weighting (D-74).** Show n_eff and flag low data on it? Or shrink on raw counts, as
   synergy does since D-123 (H9)?
3. **Map mirror for red-side displays.** Keep lanes (`mirror_to_blue`: red top stays top) or keep
   camps (point reflection)? H7 and M13 need one answer.
4. **Who picks first.** In 2026, red picked first in 54% of drafts. Should the coach take
   "who picks first" as an input separate from side (H5)?
5. **What-if scenarios.**
   - Should "1,500 gold behind" imply the usual kill, XP and tower gaps, or stay "everything else
     even"?
   - Is Δ win meant against the current state? If yes, H8 is a bug, not a choice.
6. **Game-plan phases.** Chain them (carry the end state), or keep independent snapshots and fix
   the copy (M10)?
7. **Swings triggers.** By the kill's lane zone (relabel) or by the player's role (M11)?
8. **The last 3 minutes.** Keep the 0/1 result for "win after", or drop those moments (I1)?
9. **Win paths.** Rank by win chance once the route lands, or by expected value including how
   often the route happens (I14)?
10. **Heroes "most played".** Keep it descriptive, with no clear/maybe label (I3)?
11. **Coverage.** Should their picks with no counted lane count as "not covered"?
12. **Smaller definitions:**
    - first_epic (I6);
    - pooled vs per-game kill participation (I9);
    - the baron_first denominator (I7);
    - the first-take low-data base (I5);
    - the team-style median tie (I11).

## Suggested fix order (after review)

1. **H2:** the crash.
2. **H6, H7, L1:** pipeline bugs.
3. **H3, H4, M1, M2:** wrong n and wrong values.
4. **H1 / M8 / H5:** after Q1 and Q4.
5. **H8:** after Q5.
6. **H9:** after Q2.
7. **Medium wording and baseline items.**
8. **Low items.**

Each fix lands with a test that fails without it. Pipeline fixes need a rebuild (`stratejaiz build`
for H6, H7, L1, M1, M2; `refresh_triggers` is not enough).

## Resolution (v3.2.0, 2026-11-24)

The owner approved the recommended answers ("go with your recommended answers and fix them all").
Each fix has a test that fails without it; the fixers mutation-checked 53 of them. Gates:
261 engine tests, 46/46 end-to-end checks, a clean web build. The data was rebuilt
(`stratejaiz build`, then `refresh_triggers`).

**Owner answers applied:**

1. **Draft win chance.** The side counts once, inside the start. Each counted lane adds a fifth of
   its log-odds edge over the side's neutral lane:
   `win = σ(logit start + ⅕ Σ [logit p_lane − logit p_even])`. A favoured pick can never lower it.
   All lane thresholds use the side-neutral lane `p_fair`. One helper holds this:
   `advise/draft_chance.py`.
2. **Patch weighting.** Shrunk rates and intervals in matchups, baselines and item lift use raw
   counts (as synergy has since D-123). `n_eff` is kept.
3. **Map mirror.** One lane-keeping mirror (`mirror_to_blue`) everywhere: Herald, wards, fights.
4. **First pick.** "Who picks first" is a separate input (API `first_pick`; a "1st pick" toggle on
   the draft).
5. **What-ifs.** Δ win is measured against the current state. DR runs on each matched state's own
   change, the M6 transition is a delta, and options carry `neighbour_distance`.
6. **Game-plan phases.** Independent snapshots, with corrected copy.
7. **Swings triggers.** Relabelled by lane zone.
8. **The last 3 minutes.** The 0/1 result is kept and documented.
9. **Win paths.** Ranked by win chance once the route lands; the API says so (`best_basis`).
10. **Heroes "most played".** Descriptive, with no clear/maybe label.
11. **Coverage.** Unchanged.
12. **Smaller definitions.** Current definitions kept; labels fixed where they misled.

**Re-checked after the fixes (live API):**

| Check | Before | After |
|---|---|---|
| Mirror lane (same champion both sides) | blue 52.7% counted again on top of the start | adds ~0 (only player form) |
| Mirror draft, T1 vs Gen.G | side edge counted twice | +0.7 pts blue, +0.6 pts red (form only) |
| Saved 100 Thieves vs Fnatic draft | 55.1% | 52.4% |
| Scouting Zeu5 / Fuego / TBD-1 | TypeError | loads |
| First pick red | labels B1, R1… | R1, B1, B2, R2… |
| Item ownership share > 100% | 10,531 rows | 0 |
| Median level at 0:00 | 1.5 | 1.0 |
| Atakhan kills kept | 528 | 1,267 |
| Red Herald conversion top/bot | ~13% | ~87% |
| What-if "+1,500 gold at 15:00", dragon Δ | −9.5 pts | +4.2 pts |
| Fnatic top K'Sante (12% of games) | drift "0%" | not drift |
