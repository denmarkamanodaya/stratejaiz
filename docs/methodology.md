# Methodology

How stratejaiz turns professional match data into a draft and game plan, and how that answers
Category 2 (Macro Scouting & Draft Management System).

## The problem

Before a match, a coach has hours of games to watch and a spreadsheet of picks and bans to maintain.
The questions are always the same: what does this opponent repeat, how do they change during a
Fearless series, and what should we do about it? stratejaiz answers them from the data and shows how
much evidence is behind each answer.

## The data

We use only the official GRID match files provided by the hackathon: 1,739 professional games,
recorded event by event. The engine reads the raw events, rebuilds each game as a state every 30
seconds (gold, experience, kills, towers, dragons and so on), then builds summary tables per team,
player and champion. The repository contains no match data.

## From data to answers

| Coaching question | How stratejaiz answers it |
|---|---|
| What picks and bans repeat most often for this opponent? | Counts their picks and bans by role, patch and side, and ranks findings by how large and how certain they are |
| How does their draft shift in Fearless games 3, 4 and 5? | Compares their picks and bans game by game, shows which champions they turn to later, and marks those already locked in the current series |
| What should we pick next? | Scores each option on win chance, lane matchup, player comfort and role coverage, against their likely picks |
| How does this draft change our chances? | Updates a win chance after every pick |
| What do we do once the game starts? | Searches the next nine minutes for our strongest options, given how this opponent usually replies |

## The models

- **Win chance.** Boosted decision trees with calibrated probabilities. More gold, towers or dragons
  can never lower the predicted chance.
- **Lane matchup.** A regularised regression that borrows strength from a champion's overall record
  when a matchup is rare.
- **Similar situations.** For any game state, the engine finds the closest professional situations at
  the same minute and measures what happened next.
- **Opponent habits.** Estimates what this team does in a given state. Teams with few games stay
  close to the league average.
- **Planner.** Works like a chess engine: our options, their likely replies, three steps of three
  minutes each. It presents ranked options with trade-offs. The coach decides.

No language model writes or calculates anything in the app. Sentences are fixed templates filled with
the engine's own numbers.

## How we tested it

We trained on earlier patches and tested on patch 16.7 and later, so the models were scored on games
they had not seen. Games from one series never appear on both sides of the split.

- The win-chance model beat a gold-and-time baseline by 3.1% on log loss. Our target was 5%, so we
  missed it, and we report that.
- We built a second win-chance model that also knows the champions. It scored slightly worse, so the
  planner does not use it.
- We checked results by hand against the raw match events and fixed every error we found. See
  [`docs/audit/`](audit/) and [`docs/eval/`](eval/).

## Limits

- Small samples are flagged as low data. Lane and counter scores need at least 10 professional games.
- Results describe what professional teams did in similar situations. They do not prove that a choice
  causes a win.
- Champion matchups carry a weak signal in professional play, so they are shown with their sample size.
- The data covers LCK, LCS, LEC and LTA. It has no LPL or international events.
