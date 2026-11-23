# P6 · Planner (the chess engine's search)

**Dates:** Dec 21–27 · **Depends on:** P4, P5 (M3, M5, M7) · **Design:** `docs/04-chess-engine.md`

## Goal

Given both teams, both comps and a game state, compute our best line for the next ~9 minutes, with
branches for the opponent's likely replies and builds that answer their comp.

## Tasks

1. **Action labels:** for every team-frame, record what each team did in the next 3 minutes (macro
   action set from M4), so pairs are known as (our action, their response).
2. **M6 transition model** (`planner/transition.py`):
   - `sample_mean(state, our_action, their_response)` = mean next state over M3 neighbours that did that pair.
   - Returns the state and n.
   - Falls back to "our action, any response" when the pair has n < 15, and flags the fallback.
3. **Legal actions** (`planner/actions.py`): objectives only inside observed windows (`objective_windows`); towers only if standing; reset/farm always legal.
4. **Search** (`planner/search.py`): expectimax with beam 4, depth 3 (3-minute steps):
   - their replies = top 3 from M7 for the opponent, renormalised;
   - leaf = M5 with both comps;
   - prune nodes with n < 15.
   
   Output: principal variation + one branch per likely reply, each step with ΔWP interval and n.
5. **Build choice** (`planner/builds.py`):
   - per our player: core build path (P4) + situational items vs their comp;
   - situational items are ranked by item lift against their champions and filtered by Data Dragon
     tags (e.g. anti-heal when their comp heals, magic resist vs AP-heavy comps);
   - each item gets a timing target from the item clock.
6. **Power-spike windows** (`planner/spikes.py`): merge both comps' spikes (P4) into fight and danger windows on one clock.
7. **Decision evaluation** (`planner/evaluate.py`):
   - doubly robust value of each option (Q from M1 after M6, propensities from M7);
   - overlap guard (π ≥ 0.05, n ≥ 15, weights clipped at 20);
   - regret function;
   - bootstrap interval by series.

   The search ranks options with it; Turnaround reuses it (`08-turnaround.md` §4).
8. **Backtest** (`ml/eval_planner.py`): on held-out games, compare the WP of teams whose actual next 9 minutes matched the planner's line against teams that did otherwise, in matched states. Report the gap with an interval. It is a sanity signal, not proof.

## Exit criteria

- One plan in < 300 ms (owner's Mac); Match Prep in total < 1 s.
- Sanity checks:
  - the planner never proposes Baron before its observed window;
  - with a big gold lead it prefers objectives over reset;
  - removing M7 (uniform replies) changes lines for opponents with strong habits.
- Unit tests on a synthetic state space: search picks the known best line; pruning drops low-n nodes; fallback is flagged.
- On a synthetic confounded dataset, DR recovers the true action value where the naive neighbour
  mean is biased. Options below the overlap guard are never returned.
- Backtest numbers written to `docs/eval/`.

## Risks

| Risk | Mitigation |
|---|---|
| Sparse (action, reply) pairs | Fallback to action-only, then prune; depth 2 if needed (cut order) |
| Planner looks confident on thin data | Every step shows n and interval; low-n steps listed, not hidden |
