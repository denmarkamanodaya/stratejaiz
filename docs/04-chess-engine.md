# 04 · The chess engine (opponent-aware match prep)

The owner's idea, 2026-11-20: treat the game like chess. Every champion is a piece with its own
traits, and every move is a computed result. A coach picks **our team + our 5 champions** and **the
opponent + their 5 champions**. The engine computes our best line by the clock (moves, items,
builds) and how to answer this opponent's habits.

## Why "chess, adapted"

Chess is a chess engine's easy case: turns, full information, exact rules. League is simultaneous,
partly hidden and noisy, so we change three things:

1. **Expectimax, not minimax.** We plan against the opponent's *habitual* responses (what team ABC
   actually does in similar states), not a perfect opponent. That is exploitative play, which is the
   point of scouting.
2. **Shallow search.** Depth 3 steps of 3 minutes (about 9 minutes ahead). Pro data thins quickly as
   lines get specific, and every node shows its n.
3. **Learned evaluation.** The evaluation function is a calibrated win-probability model trained on
   pro games, not hand-written piece values.

## Concept map

| Chess | stratejaiz | Built from | Phase |
|---|---|---|---|
| Piece values and traits | **Champion profile** per champion × role: lane strength (GD15), scaling curve, power spikes, objective control, roam/skirmish share, damage dealt/taken share, gold efficiency, R usage; damage type, range and CC from Data Dragon | Level-ups, purchases, kills, objectives, final damage/vision/CS (`docs/01-data-contract.md`) | P4 |
| Opening book | **Draft**: Fearless board + opponent draft priors, P(they pick/ban X at slot k in game n) | `series_draft`, `draft_priority` | P4, P7 |
| Position evaluation | **M5 comp-aware win probability**: game state + both compositions → WP(t). Champions are learned embeddings in a factorization machine (FM), so sparse champion pairs borrow strength from similar champions | `team_frames`, `participants` | P5 |
| Piece vs piece | M2 lane matchup + **duo synergy** (bot+support, jungle+mid) from the FM pair terms | `participants` + results | P5 |
| Tempo and threats | **Power-spike timeline**: both comps' level-6 and item-completion spikes on one clock. Windows where our summed spike lead is positive are fight windows; theirs are windows to avoid or trade | Profiles + item costs | P4 |
| Opponent style | **M7 opponent policy**: P(team ABC takes action a \| similar state), shrunk toward the league average by their n. Plus player habits: mid roam timing, jungler start side and first gank lane, support roams, death zones | Objectives, kills, positions per team and player | P5 |
| Move generator | Macro actions per 3-minute step (dragon, grubs, Herald, Baron, plates/tower by lane, skirmish, reset/farm) + **build choice** per role vs their comp (item lift + Data Dragon tags, e.g. anti-heal against healers) | `item_lift`, Data Dragon | P4, P6 |
| Transition | **M6**: the next state after (our action, their response), sampled from similar pro states where that pair happened (M3 index) | M3 + action labels | P6 |
| Search | **Planner**: expectimax / beam search, depth 3, our 8 actions × their 3 most likely responses, leaf value = M5 | M5, M6, M7 | P6 |
| Game record | **Match Prep report** | Everything above | P7, P8 |

## Planner algorithm

```
plan(state0, our_comp, their_comp, their_team, depth=3, beam=4):
  frontier = [(state0, line=[])]
  for step in 1..depth:                       # each step = 3 in-game minutes
    candidates = []
    for (s, line) in frontier:
      for a in legal_actions(s):              # objectives that are up, lanes with towers, reset
        value = 0; n_min = inf
        for (r, p_r) in top3(M7(their_team, s)):        # their likely replies, renormalised
          s_next, n = M6.sample_mean(s, a, r)            # similar pro states that did (a, r)
          value += p_r * M5(s_next, our_comp, their_comp)
          n_min = min(n_min, n)
        candidates.append((value, s_next_expected, line + [(a, replies, n_min)]))
    frontier = best `beam` candidates by value, ignoring nodes with n_min < 15
  return principal variation (best line) + the alternative branch for each likely reply
```

- **Legal actions** come from the state: dragon/Baron/Herald/grubs only inside their observed
  windows (P4 `objective_windows`), and towers only if still standing.
- **Cost:** 8 actions × 3 replies × beam 4 × depth 3 ≈ 300 evaluations. Each is a kNN lookup plus a
  model call, so a plan takes well under 300 ms.
- **Confidence:** each step reports n (supporting pro states) and the ΔWP interval. Steps with n < 15
  are pruned and listed as "not enough data", never guessed.

## Decision evaluation (doubly robust)

The value of each option at a state uses a **doubly robust** off-policy estimate:
- outcome model = M1 after the M6 transition;
- behaviour policy = M7 propensities.

An option is shown only where similar pro states actually took it (π ≥ 0.05, n ≥ 15). The same
evaluator ranks options in the planner and computes **regret** in Turnaround after a loss
(`08-turnaround.md` §4).

## Match Prep report (one call: `POST /v1/match/prep`)

| Section | Content |
|---|---|
| Verdict | Pre-game WP (M5 at 0:00) with interval; who scales better and when (crossover minute) |
| Lane by lane | M2 matchup per role: score, GD15, n; lane plan (trade windows from power spikes, gank risk from their jungler's habits) |
| Power-spike timeline | Both comps on one clock; our fight windows and danger windows |
| Best line by the clock | Principal variation, e.g. "6:00 grubs → 9:00 bot plates → 12:00 dragon", with the branch if they reply differently, each step with ΔWP and n |
| Builds | Per our player: core build + situational counter items vs their comp, with timing targets (item clock) |
| Opponent dossier | Team identity, draft priors, objective habits, player habits and death zones, head-to-head |
| Fearless note | Their likely remaining pool if this is game N of a series |
| Export | Markdown/CSV |

## Honesty rules

- **Options, not orders.** The planner returns the best line plus alternatives, each with ΔWP, n and
  trade-offs; the coach decides. Riot's policy allows products that "highlight decisions that are
  important and give multiple choices", and lists "apps that dictate player decisions" as
  unapproved (D-33). Pre-game and review only, never in-game.
- Every number shows n; low-data nodes are pruned and listed.
- The output describes what pro teams in similar states did and how it went. It is not a guarantee
  and not a causal effect.
- Planner depth stays at 3 or less; if data is thin it drops to 2 (cut order in `STATUS.md`).
