# stratejaiz

League of Legends scouting and game-plan engine for coaches, built for the **Sky's The Limit 2026 –
Cloud9 x JetBrains Hackathon**.

Category 2 (LoL): Macro Scouting & Draft Management System.

**Match Prep, a chess engine for League.** Enter your team and five champions, then the opponent's
team and five champions. stratejaiz treats each champion as a piece with measured traits (lane
strength, scaling, power spikes, objective control). It scores positions with a win-probability model
trained on pro games, and searches the next minutes of the game against this opponent's real habits.
You get your best line by the clock, the branch for each likely reply, and builds that answer their comp.

The plan is a **timeline you scrub**. Drag to any minute and see:
- the items, gold and level each of your players should have by then;
- where their fights usually happen at that moment;
- the options at each decision point, with how often each worked for pro teams.

**Built for Fearless Draft.** Every series in the data is Fearless: a champion picked once is gone for
the rest of the series. The Fearless series tab shows how this opponent's picks and bans change from
game 1 to game 5, which champions they turn to in games 3 to 5, and which of those are already locked
in your series. Finish a game and its ten picks lock in every later suggestion.

**Stratejaiz: scout, draft, plan.** Pick both teams (and a patch, or all data) and press Analyze:
- an overall team score, area by area, against every team with 10+ games;
- **Quick insights** in two tabs: **Gameplay** (dragons, Herald, fights, comebacks, vision, players)
  and **Heroes** (comfort picks, most played, best record, one-trick risk, pool depth, bans against
  them), ranked by how big and how sure each finding is;
- **Who they play**: the champion they pick most per role, with their best record beside it.

Then the **draft** goes pick by pick in pro order. A draft coach ranks your options against
their likely pick from their own games, shows how they usually answer, and flags drift from habit,
with a live draft win chance. When the draft is done, **Open game plan** slides in.

**Play the plan** tells the game visually: champion portraits glide to where their fights usually
happen, rails show levels, gold and items filling by the clock, a power tug-of-war swings as spikes
land, objective timers count down on the pits, and each story beat spotlights its part of the map.

The game plan has five tabs: **Brief**; **Game story**, a win-chance curve with numbered moments and
hover details, where a what-if draws its own path and shades its cost; **Lanes & builds**;
**Objectives & fights**, which shows their three biggest gaps from the league, an objective clock and a
chapter per objective with options; and **Swings**, decision trees for the moments that swing a game
(a lost fight, a gold swing, an early kill). Each tree shows what came next, how often, the win chance
after each follow-up and the opponent's own habit. In Play the plan, every decision option has a
"What do these numbers mean?" drawer with the formula and the option's own numbers.

It also answers single questions, recomputing on every change:

- **Draft:** read the opponent's playbook and draft with a live score: win chance, lane matchups,
  comfort and coverage. Only matchups with 10+ pro games count. Fearless locks remove champions
  already played in the series, and ban options come from what is still open.
- **Build Lab:** a champion's build, the counter build and synergy; builds show under every
  drafted champion.
- **Champions:** pick, ban, presence and win rate by role and patch, which teams play it and how
  well, plus counters and what a champion is strong into.
- **Orgs:** any organization's record, form, roster, picks and bans for a patch, and its head to
  head against every opponent.
- **Settings:** tune the usage score, lane blending and the story's power weights, with a live
  preview.
- **Ask:** press `/` on any screen and ask in plain words (or hold the mic and say it): "who
  counters Rumble top?", "what do T1 do after winning a fight?". Answers come from the engine with
  no AI model and no API key; every number shows its sample size and links to its screen.

Everything is computed from professional match data recorded event by event by GRID. The app calls no
AI model: sentences are fixed templates filled with the engine's own numbers.

## Status

Version **v3.4.0** ([release notes](CHANGELOG.md)). Runs locally on desktop and laptop screens:
Stratejaiz (scouting report, draft coach, Fearless series, game plan with Play the plan), Champions,
Orgs, Settings and Ask.

Not built: reviewing an uploaded game ("Turnaround") and an AI-written plan. Some files in
[`docs/`](docs/) are the original plans and describe both. [`STATUS.md`](STATUS.md) tracks what is done.

## Running it

You need [uv](https://docs.astral.sh/uv/) (it installs Python 3.14) and Node.js 22.12 or newer. The
match data lives in the hackathon's own repo, which must sit next to this one:

```bash
git clone https://github.com/cloud9esports/stl-hackathon-2026-grid-starter.git   # next to this repo
cd stratejaiz
(cd web && npm ci && npm run build)   # the screens
uv run stratejaiz demo                # builds tables, trains models, then serves the app
```

Open http://localhost:8000. The first run reads every game, so it takes a while; later runs reuse
the results.

This repo contains no match data.

## Data licence

The GRID match data is licensed to hackathon participants only and is not in this repository. See
the data repository's `LICENSE.md`. This project is not endorsed by GRID or Cloud9.

stratejaiz isn't endorsed by Riot Games and doesn't reflect the views or opinions of Riot Games or
anyone officially involved in producing or managing Riot Games properties. Riot Games, and all
associated properties are trademarks or registered trademarks of Riot Games, Inc.
