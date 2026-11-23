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

- **Draft:** pick the opponent and a patch, then read their playbook (usual picks per role with core
  items, jungle and objective habits) and draft with a live score: a win-chance estimate, lane
  matchups, your players' comfort on their picks, and how well you can answer theirs. Pick or change
  champions straight from the score; only matchups with 10+ pro games count, and a legend explains
  every badge. Load either team's likely lineup in one click. Thin matchups blend in both players'
  form on their champions, and hovering [i] shows the breakdown. The Fearless board locks every
  champion already played in the series and suggests bans.
- **Settings:** tune how win rate and games combine into a team's usage score, and how lanes blend
  matchup history with player form, with a live preview before saving.
- **Orgs:** any organization's record, form, roster, picks and bans for a chosen patch, and its head
  to head against every opponent.

- **Champions:** every champion's pick, ban, presence and win rate across the pro games, by role and
  patch, and which teams pick it and how well (win rate pulled toward the champion's average, with
  the sample size).
- **Signature picks:** the opponent's champions where they beat everyone else's win rate, feeding the
  ban options on the draft board.
- **Counter pick (inside Champions):** the best counters for your role, and what a champion is strong into, with lane win rate, gold lead at 10 and 15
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

Working locally: Champions (with counters), Orgs, Draft and Match Prep, in the Coach Board design
(desktop and laptop). Turnaround (upload a lost game) and the hosted demo come next. See [`STATUS.md`](STATUS.md)
and [`docs/`](docs/).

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
