# Release notes

All numbers in stratejaiz come from the engine and show their sample size (n). Decision numbers
(D-N) refer to [`MEMORY.md`](MEMORY.md).

## v3.4.0 — 2026-12-27

- Fearless series: "How they draft in each game". For games 1 to 5, the opponent's most picked and most banned champions, how many picks come from their ten most-picked champions, and which champions they pick more or less in games 3 to 5. Champions locked in the current series are struck through. New `GET /v1/draft/shift/{team_id}` (D-160).
- README describes only what is built.

## v3.3.0 — 2026-11-24

- Ask stratejaiz: a drawer on every screen (`/` or the rail button) that answers plain-English questions from the engine, with no API key and no model. 17 question types (records, head-to-head, objectives, dragons, after-fight, Swings, counters, lane matchups, champion stats, team picks, draft chance, team scores, formulas, help). Every number carries its n and low-data flag and links to its screen; push-to-talk voice and read-aloud through the browser. The rail button uses an AI sparkle icon.

## v3.2.1 — 2026-11-24

- Snowball and Comeback rates are the raw record behind their n (e.g. Fnatic leads converted 91.7%, 22 of 24, was a patch-weighted 99.8%).

## v3.2.0 — 2026-11-24

- Analytics audit with raw-GRID hand-checks (docs/audit/), and every finding fixed:
  - draft win chance counts the side once, and a favoured pick never lowers it;
  - scouting no longer crashes for small teams;
  - Snowball / Comeback show the true number of games led or trailed;
  - red-side maps use one lane-keeping mirror (Herald conversion was ~13%, now ~87%);
  - item ownership over time stays at or under 100%;
  - what-if Δ win is measured from the current state;
  - matchup rates use raw counts;
  - Thornbound Atakhan is counted.
- Draft: a "1st pick" toggle (since 2026, side and first pick are separate).
- Differences read "pts"; trigger labels name the lane; the story-curve copy matches the engine.
- Circle gauges are back; the score and draft-chance cards are wider; "Open the draft" sits inside
  the score card.

## v3.1.0 — 2026-11-24

- New interface: the Analyst Console design system. New fonts, graphite surfaces with one Ember accent, square corners, cut-corner primary buttons, mono labels and numbers, Ember tabs and rail, a chart grid; dark and light themes both at WCAG AA contrast.
- No round shapes: cut-corner tree nodes, an octagon gauge for the chances, diagonal-cut bar ends, diamond pins and markers.

## v3.0.0 — 2026-11-24

- Settings redesigned: theme (System / Dark / Light), motion and first patch filter; six more engine values (lane push / survive, draft team records and linked-teams gate, dragon thresholds, insights false-discovery rate); a fixed-rules table; a formula library with a calculator per formula.

## v2.3.0 — 2026-11-24

- Game story chart: one smooth win-chance curve with numbered moments and hover details; what-ifs draw their own path with the cost shaded; detail lanes on demand.
- If/then as decision trees: when each moment happens, win chance after each follow-up (with n), this opponent's own habit beside all pros, good-vs-bad compare per lane, and their likely answer as a second step.
- 'What do these numbers mean?' drawer on decision options: the formula with the option's own numbers.
- New Swings tab holds the if/then trees; the minute-by-minute detail panel is removed from Game story.
- Objectives & fights reads as a story: their three biggest gaps from the league, an objective clock against the league, and numbered chapters with our options.

## v2.2.1 — 2026-11-24

- Team and org pickers list every org on focus and filter as you type (the old list only showed the current team).
- Scouting notes the data scope: LCK, LCS, LEC and LTA; no LPL or international events.
- Play the plan map: optional 'Their wards' layer (where they ward, or vs the league) per phase.

## v2.2.0 — 2026-11-24

- **Stratejaiz is the home screen.** The old Match room is removed; the scouting report, the draft
  and the game plan live under Stratejaiz. Old links redirect.
- **Champions** is a clean ranked list in the centred layout, with a drawer for builds and counters.
- **The draft chance now knows the teams:** before any lane counts it starts from the side plus
  both teams' records on the sides they play (pulled toward the league), shown under the ring, with
  a formula-first "How is this computed?" drawer. Team records count only when the two teams are
  linked (2+ shared opponents or a head-to-head game); otherwise the side alone sets the start, and a
  coverage line says so.
- **Orgs** (was Teams) is a centred dossier with a quick "Scout in Stratejaiz".

## v2.1.0 — 2026-11-24

### Story upgrades (D-134 to D-137)

- **Opponent thesis:** one sentence and three phase chapters at the top of the Match V2 report,
  each chapter opening the card it came from.
- **Game shape:** both teams' average gold lead at 10, 15, 20 and 25 minutes, with where the lines
  cross.
- **Mirror scorecard:** our area percentiles against theirs, with the edge per area.
- **Visible certainty:** a 95% range on every share, win rate and per-game count; findings marked
  clear or maybe after a false-discovery check; clear findings rank first.
- **What changed:** their latest patches against earlier ones, and new picks in their pool.
- **Win paths:** three routes to a win on the Game story page, with the win chance once each lands.
- **Data receipt:** games, patch span and last game on every scouting card.
- **Play the plan:** champions now sit at their usual fight spots on their own side; power is the
  trained win model's chance from the expected gold gap.
- **Match V2:** comfort picks per player in Who they play; an explainer on What changed; Open game
  plan moved into the chance panel; the game plan's scrubber appears only during Play the plan.
- **Decision moments in Play the plan:** each decision pauses with its top options on the map and as
  cards (win-chance change with its range, how often pros chose it), their likely answers as a fork,
  what happens if the move lands or fails, and a decision timeline to jump between them.
- **Play the plan reads the outcome first:** the main bar is the plan's win chance; draft gold
  scaling is a labelled line under it; a verdict at 35:00; map as tall as the rails, captions and
  the scrubber under the stage.
- **Draft playbook:** opens first, drops the record tiles, groups the game plays, and adds Fast start
  and Slow start tabs: how their games go when they get 2+ kills by 10:00 or not.
- **Match (old)** is being retired and is no longer reachable from the rail.
- **Faster engine:** the draft coach answers in about 45 ms (was about 430 ms); a new game plan
  takes about 0.8 s (was 1.6 s) and repeats in milliseconds.

## v2.0.1 — 2026-11-24

### Play the plan v2 (D-133)

Play the plan now tells the game with pictures instead of paragraphs.

- **Power tug-of-war.** A bar across the top shows team power: gold, champion levels and power
  spikes reached. It moves as the clock runs, and a label pops up on the side that just spiked. The
  plan's win chance sits on its own track below it.
- **Champion rails.** Both teams' champions sit beside the map. Each has a level ring, gold against
  the lane opponent, the items most pro games own by that minute (in buy order), and the next item
  with its usual time.
- **Champions on the map.** Each champion's portrait sits in the zone where its kills and deaths
  usually happen in that phase, on its own team's side. Portraits glide between phases. Low-data
  champions get dashed borders.
- **Moments you can see.** When an item completes or a spike lands, the portrait glows and a chip
  such as "+Black Cleaver" floats up. Dragon and Baron pits show a countdown ring. Their jungler's
  likely zone glows red, gank beats draw an arrow, and each story beat dims the map around its focus.
- **Follow a champion.** Click any portrait or rail row and the spotlight tracks that champion.
- **What if.** The plan's scenarios switch from the stage header.

Engine: new route `POST /v1/match/story-frames`. Two power weights are in Settings (`story`).

## v2.0.0 — 2026-11-24

### Match V2: clean scouting (D-126, D-131, D-132)

- Pick both teams and an optional patch, then Analyze. The report opens with an overall team score:
  a percentile against every team with 10+ games, area by area.
- **Quick insights** has two tabs:
  - **Gameplay insights:** dragons, Herald, teamfights, comebacks, vision and players.
  - **Heroes insights:** comfort picks, most played per role, best record when it differs from most
    played, one-trick risk, pool depth, and champions banned against them.
  Both are ranked by how far a finding sits from its baseline and how many games back it.
- **Who they play** shows the champion they pick most in each role. When another champion has a
  better record, it appears underneath as "Best record" (with a low-data flag when it rests on
  fewer than 10 games).

### Open Match: a draft coach (D-127 to D-130)

- One pick board in pro pick order. On our turn our side opens the picker; on theirs, their side does.
- For every pick, the coach ranks our options against their likely pick in that lane, from their
  own games. It shows how they usually answer our picks and flags when they drift from habit.
- The draft win chance updates on every change.
- When all ten picks are in, **Open game plan** slides in the game plan for this exact draft.

### Draft story layer (D-124)

Phase-aware ranked cards on the draft: what matters now, how big and how sure, with evidence.

### Also

- The old Match room's roster is now labelled "Their comp in this match". Its n reads "player
  games", and each row shows the most-played champion for comparison.
- Pointer tooltips now open next to the pointer on every screen.
- The footer is centred, and the Riot notice stays.

## v1.0.0 — 2026-11-24

The first stable version.

- **Engine:** GRID data into bronze, silver, static and gold tables. Trained win-probability and
  lane models. An expectimax planner over the opponent's habitual replies (the "chess engine").
- **Match room:** one page for Scout, Draft and Game plan, with a Match Bar on every screen and
  role icons. The game plan is a 0–35 minute scrub timeline: items, gold and level by the clock,
  safe lines, the enemy jungler's likely position, and options at each decision point with if/then
  branches.
- **Build Lab:** a champion's build, the counter build, and synergy, with builds under every drafted
  champion.
- **Prep Studio:** Brief, Game story (with Play the plan), Lanes and builds, Objectives and fights.
  Also: vision map of their control wards, dragon soul by element, Herald drops, Baron conversion,
  teamfights, and player duels against the role average.
- **Library:** Champions (with counters), Teams (orgs: record, roster, picks, bans, head to head),
  Settings (usage score and lane blending, with a live preview).
- **Storytelling:** ranked insight cards with evidence drawers, and legend drawers on every legend
  screen.
