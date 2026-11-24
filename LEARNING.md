# LEARNING

Gotchas found while working with the data, newest first. Add a dated entry whenever something costs time.

## 2026-11-24: Ask (engine mode)

| Finding | Evidence | Rule |
|---|---|---|
| A 100% dev score said little about new phrasings | Parser 80/80 on the dev set; two fresh held-back sets of 40 scored 34/40 each (85%) | Keep a held-back set the parser author never sees; once it is scored and tuned on, it is burned: write a fresh one |
| A count of the sample is not its own n | Draft answer showed "5 of 5 lanes [n 5 · low data]"; head-to-head showed "22 games [n 22]" | n is the base a rate is computed over; counts of the sample carry no n chip |
| Option n must be the denominator | After-fight options showed Tower n 119 where the rate was over 237 fights | Test that option n equals the base, not the numerator |
| Typo fixes that change a letter turn real words into keywords | going→doing, change→chance, store→score | Keyword typo fix allows only a swap or one missing / extra letter, 5+ letters |
| A running server keeps old routes | `/v1/ask` returned 405 until `serve` restarted | Restart `serve` after engine route or handler changes before a Chrome check |

## 2026-11-23: untapped data and logos

| Finding | Detail | Consequence |
|---|---|---|
| Team logos are not Riot assets | Licence section 6 grants no right to any team logo; D-44 covers Riot assets only | No logos or crests (D-114) |
| Control wards carry positions | `player-lost-item` "Control Ward": 123,893 events with x,y (a ward is consumed when placed) | Best unused signal: a vision map is possible |
| Usage score is not 'most played' | A 3/3 Camille topped FURIA's top lane over 6-game champions because the usage score weights win rate 60% | Show most played as 'who they play' and the usage pick as 'best record' (D-131) |
| Mutation checks and stale bytecode | A copy-and-restore mutation left a .pyc with the same size and second, so pytest ran the mutated code | Clear `__pycache__` after mutating files, or run with PYTHONDONTWRITEBYTECODE=1 (D-156) |
| Throwaway scripts write where they run | An audit script wrote its aggregate JSON to the repo root because it used a relative path from the repo cwd | Give scratch output absolute paths in the scratchpad; check `git status` after any data script (D-155) |
| Side lives in the lane model too | M2's intercept and the lane prior both carry the side edge, so adding lane edges to a side start counted the side twice | Measure lanes against the side's neutral lane (p_even) (D-156) |
| Never clip-path a container | A chamfer on a panel would clip its dropdowns, tooltips and pickers | Cut corners only on leaf elements (buttons, logo); containers stay square (D-153) |
| Short class prefixes collide | The new tree used `.it`, already the 26 px item-icon class in shell.css, so the whole tree collapsed to 26 px | Grep `styles/` for a prefix before using it; use 3+ letter feature prefixes (`ift-`) (D-149) |
| `<datalist>` hides options once filled | Chrome filters datalist options by the input's current value, so a picker holding 'Fnatic' offered only Fnatic | Use a custom combobox that shows the full list on focus (D-148) |
| No LPL and no internationals in the LoL data | Bilibili Gaming is in the data repo only as a VALORANT team (Masters Toronto); the LoL feeds cover LCK, LCS, LEC and LTA (North, South, Cross-Conference) only, so there are no LPL teams and no MSI/Worlds games linking regions | Answer 'where is team X' from `meta/teams.csv` by title first; expect cross-region pairs to be unlinked (D-147) |
| Win rates from different leagues aren't comparable | Cloud9 Kia (Americas) and T1 (Korea) share 0 opponents and 0 games, so a 72% vs 60% record says nothing about who is better | Gate cross-team comparisons on shared opponents or head-to-head; fall back and say so (D-147) |
| Analysts want the formula, not prose | A five-section wordy explainer still left the owner asking why the other org was at 40% | Show the formula, the plugged-in terms that sum to the result, and a swap-sides check (D-146) |
| A 'chance' that ignores the teams | The draft start was side-only (M1 even game), so flipping T1 and Cloud9 Kia gave the same 52.5% | Check every headline number for the inputs it ignores; the start now adds both teams' side records, shrunk (D-144) |
| One bar, two measures reads as a contradiction | The power bar (draft gold scaling) went red at 35:00 while the plan's win chance was 95.6%, so the owner read a loss | Give the outcome its own main bar; show baselines as a labelled secondary line (D-141) |
| A draft chance before any pick looks wrong | 52.5% with no champions is the blue side's starting chance (M1 even game; blue won 52.7% of 1,733 pro games) | Label it 'blue side start' until the first pick (D-140) |
| A timed hold makes decisions flash past | Play resumed after the hold, and the stage swapped layout at the same moment | Pause at decisions until Continue; keep one top strip whose content changes (D-140) |
| Aggressive vs passive needs a definition the data supports | GRID has no intent; early kills by 10:00 split games cleanly (league median 1 kill) | Name the classes by what happened (fast start, slow start), state the cut in an [i] (D-139) |
| Many small model calls dominate the planner | 72 one-row-batch M1 calls per plan; batching each beam level halved the cold plan with identical output | Batch model calls per search level; compare outputs byte-for-byte before and after (D-134) |
| A cache keyed without Settings goes stale | A test swapped Settings directly and later tests read cached values from the old Settings | Put the Settings JSON in every cache key, not only a clear-on-save (D-134) |
| Certainty can erase the story | With intervals and an FDR check, borderline findings (61% of 69 fights) turn "maybe" and the thesis vanished | The thesis reads the raw score and shows "maybe" on the chapter; ranking still puts clear findings first (D-136) |
| Planner line values are optimistic | The win chance after a 3-move line assumes every move lands (88-99%) | Lead with the win chance once the route lands; show the line value as "up to" (D-137) |
| Averaging scattered hexes lands nowhere | A weighted centre of a champion's top hexes fell between two hot areas | Anchor on the busiest hex and average only its neighbours (D-137) |
| Heatmaps are not positions | `heatmaps` holds kill and death spots from blue and red games mixed, so its top hex can sit on the wrong side of the map | Fold to side-free zones (lane, river half, own jungle half, base) and place them on the team's own side (D-133) |
| Class names collide across screens | `.sr-row` already existed in the scout roster, so the new rails picked up its styles | Prefix new component classes per feature (`s2r-`, `sm-`, `pw-`) and grep before naming |
| Glide clocks fire events many times | Animating the drawn clock in small steps made every scrub look like play and fired dozens of item chips | Fire events from the story clock's single 30 s steps, draw from the glided clock |
| Fixed tooltip far from pointer | `position: fixed` inside a transformed ancestor (entrance animation) is placed relative to that ancestor, not the viewport | Render pointer tooltips through `createPortal(…, document.body)` (`useTip`, 2026-11-24) |
| Ban share ranks by gap, not size | Varus is banned against FURIA most (35%) but ranks below Gwen (30%) because its league ban rate is higher (24% vs 14%) | Expected: cards rank by distance from baseline x confidence; the evidence table lists raw shares (D-132) |
| A comp is not scouting | The old Match roster showed the comp set for the match, with player games as n | Label it 'their comp in this match' and say 'player games' (D-131) |
| Two lane numbers disagree | 'Viktor beats Taliyah 52%' (pro matchups) next to '+7.3 pts for us' (draft score, which blends in player form) | Show the draft score's blended lane where the points come from, and label the raw one 'in pro games' (D-129) |
| A lone pick scores zero | The draft score counts a lane only when both sides picked, so a first pick always showed +0.0 | Score options against the other side's likely pick in that role; say in the header when a lane counts later (D-127) |
| Hypothetical scoring is slow | 14 draft scores per coach step took 1.4 s, 60% in per-role best answers | Skip answers for win-chance-only scores and memoise per request: 0.6 s (D-127) |
| 'Usually' on one game | 'They usually answer with Jhin (1 of 2)' overclaimed | Say 'once (2 games)' when the count is 1 (D-127) |
| A patch filter empties lineups | Usage lineups on a single patch (5 games) returned no champion per role, so the 5-pick request failed | Patch-filter only the opponent; fall back per role to the all-patch pick and label it; keep our side on all patches (D-126) |
| Lexical patch sort | "16.17" sorted before "16.9" | Sort patches as numbers, newest first (D-126) |
| A zero baseline inflates habits | "They ban Varus 25%" vs 0% ranked first in ban phase | Compare ban habits with the league ban rate (D-124) |
| Small-sample ratios lead the story | Coverage 3 of 3 (n 3) out-ranked real ban options on a 10-point scale | Give bounded ratios their own scale (0.5) so a full score = effect 1 (D-124) |
| Patch-weighted counts break shown n | Synergy shrunk on patch-weighted sums showed 7/16 as 69% | Shrink on raw counts so the rate matches the n shown (D-123) |
| A function named `top` | A mock's `function top()` collided with `window.top`; the page stayed blank | Never name globals after window properties (top, name, status) |
| Effects keyed on the whole setup | Every draft click refetched the plan, timeline, duels and insights | Key fetches on the request JSON, not the setup object (D-123) |
| Relative gaps inflate tiny shares | "Herald bot 2% vs league 9%" ranked first with a relative effect | Shares and win rates use a fixed 10-point scale (D-122) |
| Eye strain was not contrast | Every text token already passes 4.5:1 | Fix density and hierarchy, not colours |
| Specificity beats intent | `.studio .st-page { display: flex }` silently overrode the Objectives grid (`.st-obj`); the map vanished | Scope page-specific layout under the same parent selector |
| SVG charts scale their text | A 1200-unit viewBox stretched to a wide screen made 12px labels huge | Cap chart width (`max-width`) instead of growing the text |
| CSS cannot animate SVG line attributes | `transition: x1` does nothing in Chrome | Animate transforms or opacity instead |
| Neutral kills are often missing | `neutral_kills` is null in 37% of participant rows; adding it to minions made CS null and dropped those games | Missing neutral kills count as 0 (D-119) |
| GRID damage is all targets | `damage_dealt` includes minions and structures (~5-8k per minute) | Labelled "total damage", never champion damage |
| Gold swing needs the game to last | Team frames stop at the end, so 33% of Baron windows have no swing (game ended or frames end) | Swing shows its own n |
| Fight win rate needs decided fights | Raw wins/fights gave the league 45% because even fights count for nobody | Win share = wins / (wins + losses); league 50% |
| Herald drops sit in the river a lot | 26% of league drops are in a river and 18% in a jungle; they walk to the nearest lane | Lane conversion only for drops in a lane (D-116) |
| Phase timings were capped at six | The Herald drop fell off the Mid card behind earlier entries | The drop is added after the cap (D-116) |
| Oracle Lens "lost-item" is a trinket swap | Its events are not sweeps and carry no sweep position | No sweep layer in the vision map (D-115) |
| Stealth wards are mostly trinket swaps in base | 88% of Stealth Ward "lost-item" events are in base | The vision map uses control wards only |
| Coarse zones hide habits | With 11 zones every team looked like the league | Spots are 1,500-unit cells named by the nearest landmark |
| Unused signals already parsed | `objectives.subtype` (drake element), Eye of the Herald use, Hand of Baron / Bloody Petals buffs, multikills, respawns, silver vision/CS/damage, assists | Audit list in D-114 |

## 2026-11-23: game plan

| Finding | Detail | Consequence |
|---|---|---|
| A what-if that starts mid-phase changed nothing | "Lose first dragon" at 7:00 left the 6:00 laning decision untouched | The phase's decision moves to the scenario clock (`decision_for`) |
| A browser tab against an old server crashed the SPA | New web build read `plan.story` from a server started before the engine change (`undefined.map`) | Restart `stratejaiz serve` after any engine change before checking the UI |
| Hash navigation does not reload | Navigating to the same URL with `#prep` kept the old JS and state | Use `location.reload()` when checking a fresh build |
| Situational items repeated the core | Black Cleaver was both core and "lift vs Pantheon" | Situational list skips core items |

## 2026-11-23: lane estimates

| Finding | Detail | Consequence |
|---|---|---|
| "Answer exists" is not "we answered" | Coverage said 100% while our Gnar was not favoured vs Rumble | Coverage judges our actual pick (D-109) |
| Team records include team strength | A strong team goes 15/19 on many champions | Form compares a record with the player's or team's own average |
| Rosters change inside the data | Fnatic's 15/19 Rumble was an earlier top laner; the current roster player has 5/6 | Form uses the current roster player; the comfort-pick badge shows the team record |
| Scroll containers clip tooltips | The role picker's `overflow: auto` cut the new tooltip cards off | Popovers that host tooltips don't scroll; left-side cards open rightward |
| A zero weight must not add basis | With form weight 0 the form games still counted toward the 10-game basis | Basis adds form games only when the prior is used |

## 2026-11-23: scores without a basis

| Finding | Detail | Consequence |
|---|---|---|
| Model fallbacks looked like data | M2 gives ~52–54% for any pairing with no games; the draft score summed five such lanes into "+2.7 pts" | Only lanes with 10+ games of the pairing move the estimate; the rest show "no basis" (D-105) |
| Automated UI tests write to the owner's browser | The test click-through filled the draft board in the owner's Chrome profile; localStorage kept it | Reset game / Reset series buttons; clean up after any browser test that writes state |
| Browser tests change the owner's saved state | A Draft Score picker test replaced the owner's own TOP pick (Gnar) | Note the state before any browser test that writes, and restore it afterwards |
| Greedy role assignment hides off-role picks | Champions picked with the "All" filter land in whatever role is free (Corki jungle, Aatrox support) | Off-role flag when a champion has fewer than 10 pro games in that role |

## 2026-11-23: Orgs and Draft analysis

| Finding | Detail | Consequence |
|---|---|---|
| Per-game history breaks the hosting rule | A head-to-head game list is per-game rows; the hosted demo may hold aggregates only | Head-to-head is built from summed tables (`org_matchups`, `h2h_champions`); no game list anywhere |
| Team habits tables are all-patch | `jungle_paths_team`, `objective_windows`, `team_tendencies` have no patch column | Playbook "game plays" are labelled "all patches"; form, roster and picks follow the patch |
| Shared setting caused surprises | Browsing Orgs changed the Match Prep opponent | Orgs keeps its own `orgTeam`; "Set as opponent" copies it |
| Removing the strip removes its controls | The Edit-lineup drawer held our team, side and series length | Draft's step 1 now sets them; check what a component carries before removing it |

## 2026-11-23: team records

| Finding | Detail | Consequence |
|---|---|---|
| Patch-level records are tiny | Ezreal on 16.17: 10 games across 3 teams (Cloud9 Kia 5/5); a 90% headline is 9 wins | Shrink toward the champion's average (K = 10) and flag n < 10; all-patch view is the default for signatures |
| In-patch prior can itself be extreme | Within one patch the champion's average can be 90% (n 10), so shrinkage barely moves a 5/5 | Prefer the all-patch window for ban decisions; patch view is for exploring |
| Test ASGI client keeps %20 raw in paths | `/v1/champions/Xin%20Zhao/teams` 422s in tests but works over real HTTP | Tests use single-word names; e2e covers the encoded path |

## 2026-11-23: PU redesign notes

| Finding | Detail | Consequence |
|---|---|---|
| Browser kept the old build | FastAPI StaticFiles lets the browser reuse a cached index.html, which points at the previous hashed bundle | HTML responses send `Cache-Control: no-cache` |
| Mock accents fail AA in light mode | Gold 3.8:1, good 3.5:1, warn 3.6:1, blue 4.2:1 on light panels; white on the dark-mode blue 2.7:1 | Darker light accents and dark text on blue (D-99) |
| Class names collide across screens | `.ban` (ban card) also matched the series grid's `lk ban` tiles | Series tiles use `lk banned` |

## 2026-11-23: P8 click-through findings

| Finding | Detail | Consequence |
|---|---|---|
| Draft order is not role order | Picks went to Match Prep in draft order, so the player cards read TOP, SUP, JG… | `assignRoles` returns picks sorted top to support |
| Off-meta drafted champions vanished from Setup | The role select lists only champions with 3+ pro games in that role, so a drafted Vladimir mid showed "Azir" | The select keeps the current pick listed |
| Override curve tells two stories | With an override, the frame at the override minute shows M1 on the 50 neighbours (about 50%); later frames converge to how those games ended (38% for one even-gold probe at 15:00) | Owner chose the result share from the override minute (D-98) |
| Prep export ignores the game number | `/v1/export/prep.md` has no `game_number`/`series_picks` params, so game 2 exports say "game 1" | Fixed: export takes `game_number` and `locked` (D-98) |
| e2e did not cover icons | The image bundle could ship without `/dd/` and still pass 19/19 | `stratejaiz e2e` checks the minimap; 20 checks now |
| Chrome downloads land in ~/Downloads | macOS privacy blocks the shell from moving files out of Downloads | Move recordings (e.g. `p8_flow.gif`) by hand |

## 2026-11-23: P7 API lessons

| Finding | Detail | Consequence |
|---|---|---|
| Inventory needs starters | Counting only completed items and boots left 3:00 inventories empty | Starter and support items join inventory; World Atlas stays "owned" because its upgrades are quests |
| Planner repeated objectives | Dragon x3 in 9 minutes from sparse fallbacks | Respawn and one-spawn rules per line (D-90) |
| Low-data counters float to the top | M2 main effects rank unseen pairs high | Supported pairs first (D-90) |
| CLI imports decide thread count | OpenMP reads its thread count when scikit-learn loads | Heavy imports inside commands; `serve` sets OMP_NUM_THREADS=1 first |
| Real commands in CLI tests | Once `demo` worked, its test built, trained and started a server that never returned | CLI tests point at missing inputs and expect exit 1 |
| `Secure` cookie on plain HTTP | Login returned 200 but the cookie was never sent back over http://localhost, so every API call got 401 | Secure only behind HTTPS; caught by the local end-to-end run, not by in-process tests |
| Bundle guard by substring is too blunt | `model/silver.py` tripped a "silver" guard | Guard on `var/` folders, data suffixes and file names |

## 2026-11-23: P6 planner lessons

| Finding | Detail | Consequence |
|---|---|---|
| Outcome-defined actions dominate search | With "skirmish won" as a move, every line was skirmish x3 at +31% WP | Only decisions are moves (D-83) |
| Action pairs are sparse | Most (our action, their reply) pairs fall back to action-only means (n < 15) | Fallback flag shown per reply; depth stays 3 |
| Weight clipping vs strong confounding | With propensities below 0.05, clipping at 20 biases DR when the outcome model is wrong | The 0.05 overlap guard matches the clip; tests use propensities >= 0.05 for the IPW half |
| Mutation testing finds weak tests | Pruning and IPW tests passed with the guard removed until given a 0 < n < 15 move and a wrong outcome model | Keep mutating every guard |
| Planning is cheap | 15 ms per plan; the M3 query is the main cost | No caching needed for Match Prep |

## 2026-11-23: P5 modelling lessons

| Finding | Detail | Consequence |
|---|---|---|
| Frames are not independent | ~65 frames per game; deep or weighted trees learn game identity | Shallow trees with 3,000-row leaves; one weight per game in M5 |
| Patch decay hurts tree models | Half-life-3 weights cut the effective sample to a few patches: holdout log loss 0.580 vs 0.546 unweighted | Decay stays for descriptive stats, not for M1/M2 (D-76, D-77) |
| Gold x clock is a strong baseline | Extra state features buy ~3% log loss; gold/XP share features added nothing | Report the honest gain; don't chase the 5% target with leakage |
| Comps memorise games | An FM with state + champion one-hots overfit within one epoch (holdout 0.624) | State as a fixed M1 offset; comp-only FM; still no win over M1 |
| Champion matchups are weak signal | Lane-level win prediction barely beats "blue side wins 56.7%" | Counters lean on intervals, n and lane GD15, not a confident verdict |
| Polars boolean sums are unsigned | `a.sum() - b.sum()` on booleans wraps around instead of going negative; "skirmish" fired on 51% of frames | Cast to Int64 before subtracting (test pins it) |
| OpenMP start-up dominates one-row predicts | HistGradientBoosting: 8-11 ms per row with default threads, 0.55 ms with one | `OMP_NUM_THREADS=1` when serving (D-81) |

## 2026-11-23: P4 gold-layer findings

| Finding | Detail | Consequence |
|---|---|---|
| No ordinary jungle camps | `BTierNPC` = scuttlers only; `ATierNPC` = grubs, Herald, drakes, Atakhan; `STierNPC` = Baron, Elder | Jungle paths come from event positions (D-75) |
| Clock spikes | 728 events in 105 games carry `currentSeconds` from 6,000 to 18 million; the next events are fine | Bronze ignores values outside 0–6,000 s and carries the last valid clock |
| Broken game clocks | One game kills Baron at 3:13, one runs ~3.5 min behind (grubs 4:33), one ends at 2:53 with 7 towers down | Spawn-floor check + 10-minute minimum in silver (D-73) |
| Spawn floors in the data | Dragon 5:16, grubs 6:01, scuttle 2:58, Herald 15:13, Baron 20:16, Atakhan 20:18, Elder 28:50 (earliest first kills) | Used as the clock sanity rule |
| Global patch decay starves old teams | Half-life 3 patches from 16.17 gives a 2025-only team n_eff ≈ 0.01 | Team/player tables weight from their own newest patch (D-74) |
| Speed | All 29 gold tables in ~2 s; full build from scratch ~25 s (bronze dominates) | No caching needed below bronze |

## 2026-11-23: P3 Data Dragon findings

| Finding | Detail | Consequence |
|---|---|---|
| Exact versions exist | Every game patch 15.1–16.17 has a `X.Y.1` Data Dragon version | Nearest-earlier fallback unused today |
| Mode copies share names | One name can have 2–4 item ids: the Rift item plus Arena/other-mode copies (six-digit ids, `maps["11"]` false) with other costs | Filter to `maps["11"]`, then lowest id |
| Quest upgrades have no link | World Atlas -> Runic Compass has no `into`/`from` in Data Dragon | Support line = 'GoldPer' + 'Vision' tags at <= 500 gold, closed over links |
| Classes drift by patch | Crimson Lucidity is boots in one patch and completed in another | Join and classify per patch |
| 211 GRID item names | Not the 189 the plan estimated | Exit counts the real number |
| Fetch cost | ~3 MB per patch (item, champion, championFull); first full fetch ~5 min | Cache once; later builds are offline |

## 2026-11-23: P2 silver findings

| Finding | Detail | Consequence |
|---|---|---|
| Item ids are global | Each GRID item id has exactly one name across the corpus. 904 World Atlas buys had no name inside their own series | Fill names corpus-wide in silver; 3,505 of 510k buys stay unnamed |
| Plate naming changed with the season | Patch 15: `destroyTurretPlateTop`; patch 16: `destroyTurretPlateTop1..3` with plates on all three tiers. Median plates per team: 3 (patch 15) vs 30 (patch 16) | Parse both forms; never compare plate counts across seasons (D-67) |
| Turret ids carry side, lane and tier | `red-turret-top-2`, `blue-turret-base-1`; inhibitors `blue-inhibitor-mid` | Tower lane comes from the id, not the position |
| Event positions are stale | Mid plate kills land in the mid zone only 82% of the time (towers 92–99%); the misses sit near bases | Use positions as evidence, never as truth; plates outrank positions for lanes |
| Roster slot order is noise | Inferred roles match `meta/rosters.csv` slot order only 56%, mismatching in every direction | Never use slot order, even as a tiebreak |
| Support item coverage | A support-line item appears in 3,470 of 3,476 team-games once names are filled | Support anchor is reliable; the other 6 fall back to evidence + prior |
| EM converges fast | Uniform prior: 84% main-role share; after 1/2/3 rounds: 96.4/98.6/99.1% | 3 rounds (D-66) |
| `meta/games.csv` lacks a patch for 2 games | Both are the meta "unfinished" games | Patch-window filters must handle null patch |

## 2026-11-23: P1 ingest findings (all 745 LoL feeds)

| Finding | Detail | Consequence |
|---|---|---|
| `seriesState` is usually partial | Full only when `includesFullState` is true (~2% of events, e.g. 59 of 3,303 in one series). Other events carry changed fields only (players present, most stats missing) | Merge partial states into a running state per game (teams/players by id). Reading `seriesState` raw gives empty snapshots |
| Unplayed game slots | `seriesState.games` lists games never started (e.g. game 4 of a 3-0): 43 phantom games, clock 0, no winner | A game counts only after `series-started-game` |
| Deaths without a champion killer | `team-killed-player` (73, executions) and `game-killed-player` (3) | Count them as deaths, never as kills |
| Assists | The killer's `killAssistsReceivedFromPlayer` delta is unreliable for counting | Assisters = players whose `killAssistsGiven` rose across the kill event; exact against the final box |
| Undo links | `player-!purchased-item` has `revertedEventId`; it matched every undo in the corpus | Revert by id; the same-item fallback is unused today |
| Purchase target names | 91% of purchase targets carry the item name (corrects the 2026-11-20 note) | Inventory id→name map fills the rest |
| Bench substitutes | Some teams list a 6th player with no champion and 0 gold (`inactive` or even `active`) | `played = champion present` |
| One mislabelled game | Series 2782482, game `3ac8f0c2…`: 4 players filed under the other team versus the draft | Excluded from silver (D-65) |
| meta vs feed | `meta/games.csv` marks 2 games unfinished, but their feeds have a winner | Trust the feed; report lists both |
| Fountain | Purchases cluster in x, y < 1,000 (blue) and > 13,500 (red) | `model/zones.py` fountain boxes at 1,300 / 13,400 |
| Speed | Whole corpus parses in ~20 s on 4 processes with orjson | No need for selective parsing |

## 2026-11-23: P0 setup gotchas

- `.gitignore` already rejects `*.parquet`, so `git add` refuses it before the pre-commit hook runs.
  The hook is the second line of defence (catches `git add -f` and data under other names). Test it
  with a forced add in a throwaway repo, never in this one.
- PyCharm (when open) rewrites `.idea/*.iml` from `pyproject.toml`: renaming the project renamed
  the module to `stratejaiz.iml` by itself. Change source roots and the interpreter in PyCharm, not
  by hand-editing the XML, or the IDE overwrites the edit.

## 2026-11-20: which player stats exist only at game end

The final snapshot has `damageDealt`, `damageTaken`, `visionScore`, `experiencePoints` and
`unitKills` (minion, neutralMinion, ward counts). `damageDealtSources` and `damageDealtTargets` are
empty lists, so there is **no damage-type split** (physical vs magic) in GRID. Damage type for
champion profiles comes from Data Dragon. Level-6 timing comes from `player-completed-increaseLevel`
events (615 in a 4-game series).

## 2026-11-20: every series in the data is hard Fearless

In 569 multi-game series (LCK, LEC, LTA, LCS, 2025–2026), no champion appears in two games of the
same series for either team. One series shows a same-team repeat, most likely caused by one of the
6-player team-games (a substitution row); P1 must confirm. Consequence: draft logic locks every
champion played earlier in the series (D-16), and pick/ban stats must be read by game number
(the champion pool shrinks game by game).

## 2026-11-20: first look at the LoL feeds (25 sampled feeds + all of `meta/`)

| Finding | Detail | Consequence |
|---|---|---|
| `actor.state.game.id` is **not** the game id | It is the per-game player object id | Track the current game from the `series-started-game` event (`target.id`) |
| No role field | `roles` is `[]` on every player | Roles must be inferred (P2) |
| Roster order ≠ role order | `meta/rosters.csv` order looks like top/jg/mid/bot/sup but is wrong often (e.g. Morgan, a top laner, in slot 3 in 101 games) | Never use slot index as role |
| Only ultimates are logged | `player-used-ability` targets are all `<champion>-r` (11,888 casts in 25 feeds) | No skill order. Ability advice is limited to R timing; ability text comes from Data Dragon |
| Item records are thin | Fields: `id`, `name`, `quantity`, `equipped`, `stashed`. A name appears only in inventory snapshots, not on the purchase event target | Build an id→name map from inventories. Costs, stats and the build tree come from Data Dragon |
| Derived item cost is noisy | Money drop at purchase: Long Sword 348 (real 350), B. F. Sword 1159 (real 1300) | Use Data Dragon cost; keep the derived cost only as a fallback |
| Positions only at events | Median ~12 samples per player from 4:00 to 14:00, with base excluded. Purchase events report the fountain position | Exclude base positions; heatmaps are of events, not movement |
| Lane positions mislead early | Position-only top/mid/bot inference agreed ~82% with each player's main role. Not side-related; likely lane swaps and roams | Add early plate-event lanes and a champion-role prior (P2) |
| Jungle and support are easy | Jungler = most neutral-monster kills (`player-killed-BTierNPC`/`ATierNPC`) before 10:00; support = `World Atlas` buyer. (2026-11-23: these are scuttlers and epic monsters, not camps; see P4 entry) | Reliable anchors for role assignment |
| No jungle pet items logged | No Hatchling/Seedling/Pup items in purchases | Cannot detect the jungler by item |
| In-game clock exists | `seriesState.games[-1].clock.currentSeconds`, pause-safe | Use it for every timing, never wall time |
| Objective windows (25 feeds) | First blood median 4.8 min; grubs 6.1–10.7; first dragon 5.5–14.7; Herald 15.3–18.5; first tower 10.6–23.5; Baron earliest 23.9 (median 26.8) | Plan phases and targets come from data, e.g. no "Baron at 4:00" |
| `moneyPerMinute` only in the final snapshot | Per-event player state has `money`, `netWorth`, `totalMoneyEarned` | Derive gold rates from `totalMoneyEarned` over the clock |
| Undo events | `player-!purchased-item` reverses a purchase; `series-!started-game` rolls back a game | Apply reversals during ingest |
| Matchups are sparse | 4,485 lane pairs; 576 with ≥3 games, 108 with ≥10, 43 with ≥20 | Shrinkage + sample sizes everywhere |
| Patch span is wide | 29 patches, 15.1–16.17 | Weight by patch distance; let the user filter |
| Python 3.14 has zstd built in | `from compression import zstd`; no extra package | Python 3.14 chosen (D-5) |
