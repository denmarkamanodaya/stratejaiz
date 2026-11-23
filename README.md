# stratejaiz

League of Legends scouting and game-plan engine for coaches, built for the **Sky's The Limit 2026 –
Cloud9 x JetBrains Hackathon**.

Category 2 (LoL): Macro Scouting & Draft Management System.

**Match Prep, a chess engine for League.** Enter your team and five champions, then the opponent's
team and five champions. stratejaiz treats each champion as a piece with measured traits (lane
strength, scaling, power spikes, objective control). It scores positions with a win-probability model
trained on pro games, and searches the next minutes of the game against this opponent's real habits.
You get your best line by the clock, the branch for each likely reply, and builds that answer their comp.

The plan is a **timeline you scrub**. Drag to any minute and see, for each of your players:
- the items, gold and level they should have by then;
- how far up their lane is safe, given where this opponent's jungler usually is at that moment;
- the options at each decision point, with how often each worked for pro teams.

**Lost a game? Turn it around.** Upload the series file of the game that just ended. Within a minute
stratejaiz shows:
- **why you lost**: the decisions that cost the most win chance, and what pro teams in the same spot
  did instead;
- **what it learned** about the opponent and about your own habits;
- **a revised plan** for the next game. One click loads it into Match Prep, with every change highlighted.

**Match V2: scout, draft, plan.** Pick both teams (and a patch, or all data) and press Analyze:
- an overall team score, area by area, against every team with 10+ games;
- **Quick insights** in two tabs: **Gameplay** (dragons, Herald, fights, comebacks, vision, players)
  and **Heroes** (comfort picks, most played, best record, one-trick risk, pool depth, bans against
  them), ranked by how big and how sure each finding is;
- **Who they play**: the champion they pick most per role, with their best record beside it.

Then **Open Match** drafts pick by pick in pro order. A draft coach ranks your options against
their likely pick from their own games, shows how they usually answer, and flags drift from habit,
with a live draft win chance. When the draft is done, **Open game plan** slides in.

**Play the plan** tells the game visually: champion portraits glide to where their fights usually
happen, rails show levels, gold and items filling by the clock, a power tug-of-war swings as spikes
land, objective timers count down on the pits, and each story beat spotlights its part of the map.

It also answers single questions, recomputing on every change:

- **Draft:** read the opponent's playbook and draft with a live score: win chance, lane matchups,
  comfort and coverage. Only matchups with 10+ pro games count. The Fearless board locks champions
  already played in the series and suggests bans.
- **Build Lab:** a champion's build, the counter build and synergy; builds show under every
  drafted champion.
- **Champions:** pick, ban, presence and win rate by role and patch, which teams play it and how
  well, plus counters and what a champion is strong into.
- **Teams:** any organization's record, form, roster, picks and bans for a patch, and its head to
  head against every opponent.
- **Settings:** tune the usage score, lane blending and the story's power weights, with a live
  preview.

Everything is computed from professional match data recorded event by event by GRID. A Claude model
writes the plan in plain words from the engine's numbers. It never invents a statistic.

## Status

Version **v2.0.1** ([release notes](CHANGELOG.md)). Working locally: Match (Scout, Draft, Game plan,
Post-game), Match V2 with Open Match and the game plan page, Play the plan v2, Build Lab,
Champions, Teams and Settings (desktop and laptop). Turnaround (upload a lost game) and the hosted
demo come next. See [`STATUS.md`](STATUS.md) and [`docs/`](docs/).

## Running it

Judges use the hosted, password-protected demo; the credentials are in the Devpost testing
instructions. To run it locally instead, clone the hackathon data repo next to this repo, then:

```bash
uv run stratejaiz build && uv run stratejaiz train   # derive tables and models into var/
cd web && npm ci && npm run build && cd ..
uv run stratejaiz serve                             # http://localhost:8000
```

This repo contains no match data.

## Data licence

The GRID match data is licensed to hackathon participants only and is not in this repository. See
the data repository's `LICENSE.md`. This project is not endorsed by GRID or Cloud9.

stratejaiz isn't endorsed by Riot Games and doesn't reflect the views or opinions of Riot Games or
anyone officially involved in producing or managing Riot Games properties. Riot Games, and all
associated properties are trademarks or registered trademarks of Riot Games, Inc.
