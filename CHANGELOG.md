# Release notes

All numbers in stratejaiz come from the engine and show their sample size (n). Decision numbers
(D-N) refer to [`MEMORY.md`](MEMORY.md).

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
