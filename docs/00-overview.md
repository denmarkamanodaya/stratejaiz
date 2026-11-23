# 00 · Overview

## Category

**Category 2 (LoL): Macro Scouting & Draft Management System.** The category brief asks for a
coaching platform that "eliminates spreadsheet chaos, elevates macro strategy, or accelerates
pre-match preparation". stratejaiz covers both featured blueprints:
- an automated **Macro Scouting Tool** (opponent habits, objective timings, game plan with branches);
- a **Modular Draft Organizer supporting Fearless Draft** (series draft board with locked champions,
  counters, and bans that target what the opponent has left).

GRID data is optional for the category; we use it as the core.

## Problem

Before a match, a coach needs to know what the opponent will do and how their own team should play
it, minute by minute. Pro data exists, but it lives in raw event feeds that nobody can read during
prep. stratejaiz turns those feeds into answers a coach can act on, with the evidence behind each one.

## Users

| User | Needs |
|---|---|
| Coach / analyst (primary) | Pre-game plan against a named opponent; counter picks for the draft; review of past states |
| Player (secondary) | Their lane matchup, item targets by minute, where fights happen |

## Features → questions → data → phase

| Feature | Owner question it answers | Data | Phase |
|---|---|---|---|
| **Match Prep (main)** | "We chose team ABC with these champions: recompute the best overall plan, moves by the clock, items and builds in our favour" (chess framing) | Everything below, plus the comp-aware evaluation (M5), opponent policy (M7) and planner search; design in `04-chess-engine.md` | P4–P8 |
| **Scrub timeline** | "Scrub to 3:00: Player A on champion A should have these items, and should not go beyond this point because the enemy usually does this" | Per-30 s frames: inventory, gold/level targets, safe lines (lane-depth death risk), enemy jungler whereabouts, gank risk, threat zones, spikes, objectives, decision options (`06-scrub-timeline.md`) | P4, P6, P7, P8 |
| **Ad-hoc ingest (between games)** | "Upload new GRID data after each game and analyse it" | Upload one series file in the hosted app → in-memory transform → merge into mergeable gold → updated Fearless locks, dossier and Match Prep (`07-adhoc-ingest-and-review.md`) | P4, PA, P7, P8 |
| **Turnaround (after a loss)** | "The game ended in a defeat → upload → train/analyse → new suggestions so it can be turned into a win" | Diagnose (WPA turning points, DR decision regret, draft/spike/lane/objective causes, their surprises) → learn (Bayesian update of their and our tendencies, loss signatures) → prescribe (draft + planner re-run, player adjustments, plan diff, "Apply to Match Prep") (`08-turnaround.md`) | P5, P6, PA, P8, P9 |
| **Post-game review** | "An analysis after each game" | WP curve, turning points (WPA), plan vs actual, items/levels vs expected, safe-line breaches, next-game Fearless state | PA, P8 |
| Champion profiles ("pieces") | "Every piece has its own characteristics" | Lane strength, scaling, power spikes, objective control, roam share, damage share, R usage; Data Dragon traits | P3, P4 |
| Planner ("every move is a computation") | Best line for the next ~9 minutes + branches per opponent reply | M5 + M6 + M7 expectimax search | P5, P6 |
| Opponent intelligence | "Check the opponent data… more intelligence/data gathering" | Player dossiers, team identity, head-to-head, draft priors, recency weighting | P4, P5 (M7) |
| Counter picker | "Enemy picks champion A. What is the best counter?" | Lane matchups from participants + inferred roles + game results + gold/XP at 10/15 min | P2, P4, P5 (M2), P7 |
| Map zones | "What is the best map position?" | Kill/death positions per phase; jungle first-clear path and first gank | P2, P4 |
| Item build + item clock | "By 5:00 we should have this item to counter champion B, otherwise farm 3 minutes" | Purchase timeline + gold over the clock (GRID); cost, stats, build tree (Data Dragon) | P3, P4, P6 (builds vs their comp), P7 |
| Ability notes | "Heroes, abilities" | R casts (GRID); skill order, runes, summoner spells (Riot API, high-elo solo queue); Q/W/E/R text and cooldowns (Data Dragon) | P3, P4, PR |
| Time-bound plan + branches | "At 4:00 roam; by 10:00 kill top and push; if the kill lands push more, else farm" | Objective and kill timings (in-game clock) + win-probability model + similar-state search | P4, P5 (M1, M3, M4), P6, P7 |
| Opponent scouting | "Their players and their enemy teams" | Draft actions, objectives per team, `meta/rosters.csv` champion pools | P4, P7 |
| Fearless draft board | Category 2 blueprint: a draft organizer with Fearless rules | `series_draft` lock sets; draft priors by game number; player pools left unlocked; FM synergy | P2, P4, P5, P7, P8 |
| Export (no spreadsheets) | Category 2 brief: "eliminates spreadsheet chaos" | Match Prep, scouting report and draft plan as Markdown/CSV; plans saved as JSON | P7, P8 |
| Live recompute | "Recompute on every change of the opponent's champion, position and so on" | In-memory gold tables + fast models behind the API; debounced SPA | P7, P8 |
| Training | "Adapt, understand and train with it" | Per-minute game states → win-probability, matchup and action-value models | P5 |
| Game plan in words | Readable plan for players | Match Prep JSON → Claude (wording only) | P9 |
| Riot API enrichment | GRID API is not allowed; the Riot API is | High-elo solo queue: true roles, Q/W/E/R skill order, runes, summoner spells, per-minute positions, large matchup samples, all used as labelled priors and backfill | PR, P2, P4, P5 |

## Scope

**In:** League of Legends pro data (LCK, LEC, LTA, LCS; 2025 to 2026-10), pre-game and review use,
simple SPA, local run for judges.

**Out:**
- VALORANT.
- A live in-game overlay (D-11).
- Ranked/solo-queue data.
- Accounts, hosting, payments.
- Any commercial use (licence).

## Constraints

- **Licence:** the data never leaves this machine and is never committed. Models are used only
  inside the project during the hackathon. AI tools are allowed with training opt-out on. Details:
  data repo `LICENSE.md`; this repo `CLAUDE.md` rules 1–3.
- **Small data:** 1,739 games, and matchups are sparse. Every number carries its n; associations are not causes.
- **Time:** submissions close Jan 12, 2027 11:00 PT (target Jan 11), solo. The engine comes first;
  the UI stays plain but must be a complete product, because Design is one of five equally weighted
  criteria (`05-rules-and-judging.md`).
- **Riot policies** apply through the rules: boilerplate, options-not-orders, no Riot artwork (`05-rules-and-judging.md`).

## Success criteria (for judging)

1. The counter picker returns ranked counters with n and an interval in under 100 ms.
2. The item clock gives an on-track / farm-N-minutes answer for any champion, enemy, clock and gold.
3. The game plan shows data-derived phase windows and if/then branches with ΔWP and n.
4. The win-probability model beats a gold-diff baseline on held-out series (`docs/eval/`).
5. Every number in the Claude-written plan traces to engine output.
6. Across a 5-game series, the draft board never suggests a Fearless-locked champion, and its bans
   target the opponent's best champions still unlocked.
7. Every item on the submission checklist (`phases/phase-10-eval-submit.md`) is delivered, including JetBrains evidence.
8. Match Prep for any two teams + comps returns in under 1 s. Its best line respects objective
   windows, and every step shows ΔWP and n.
9. Scrubbing the timeline from 0:00 to 35:00 shows, at every 30 s, each of our players' expected
   items, gold, level, safe line and gank risk, plus the enemy's likely moves, all with n. Changing
   one champion recomputes the frames in under 0.5 s.
10. Uploading a series in the hosted app updates scouting, Fearless locks and Match Prep in under
    60 s, and shows a post-game review for each finished game.
11. A held-out loss produces ranked regret moments (DR ΔWP, n), updated opponent and "us" beliefs, and
    a revised plan applied to Match Prep for the next game, in under 60 s.
