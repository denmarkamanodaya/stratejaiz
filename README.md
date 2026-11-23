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

It also answers single questions, recomputing on every change:

- **Fearless draft board:** a series draft organizer that locks every champion already played in
  the series, suggests bans against the opponent's best remaining picks, and suggests counters for your picks.

- **Counter pick:** the best counters for your role, with lane win rate, gold lead at 10 and 15
  minutes, and the sample size behind each number.
- **Map zones:** where this matchup wins and loses fights in each phase of the game.
- **Item clock:** which items by when, whether you are on track for your current gold and clock,
  and how many minutes of farming close the gap.
- **Time-bound game plan:** phase windows from real pro objective timings, with if/then branches
  scored by a trained win-probability model.
- **Opponent scouting:** draft priorities, bans, objective habits and player champion pools.

Everything is computed from professional match data recorded event by event by GRID. A Claude model
writes the plan in plain words from the engine's numbers. It never invents a statistic.

## Status

Early build (P0 foundations done). See [`STATUS.md`](STATUS.md) and [`docs/`](docs/).

## Running it

Filled in at P10. Judges use the hosted, password-protected demo; the credentials are in the
Devpost testing instructions. To run it locally instead, clone the hackathon data repo next to this
repo and run one command. This repo contains no match data.

## Data licence

The GRID match data is licensed to hackathon participants only and is not in this repository. See
the data repository's `LICENSE.md`. This project is not endorsed by GRID or Cloud9.

stratejaiz isn't endorsed by Riot Games and doesn't reflect the views or opinions of Riot Games or
anyone officially involved in producing or managing Riot Games properties. Riot Games, and all
associated properties are trademarks or registered trademarks of Riot Games, Inc.
