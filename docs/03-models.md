# 03 · Models and training

The "brain". Senior-data-engineer rule: on 1,739 games, prefer well-regularised, calibrated, simple
models with honest intervals over deep models. Every output carries n.

## Training data

- **Unit:** team × 30-second frame (`silver.team_frames`), about 1,739 games × ~65 frames × 2 teams ≈ 220k rows.
- **Features (state at t):**
  - clock;
  - diffs vs the enemy: gold, XP, kills;
  - towers, plates, inhibitors;
  - dragons and soul point (count + elemental type);
  - grubs, Herald;
  - Baron and Elder buff active;
  - side.
- **Label:** team won the game.
- **Split:** grouped by **series** (no leakage between frames of the same game or series).
  - 5-fold `GroupKFold` for tuning.
  - Final test: the latest patches (16.7+), so we measure on the newest meta.
- **Weights:** patch decay, half-life 3 patches (a newer meta counts more).

## M1 · Win probability (WP)

- `HistGradientBoostingClassifier`.
  - Monotonic constraints: more gold/XP/towers/dragons never lowers WP.
  - Then isotonic calibration (`CalibratedClassifierCV`).
- Baseline: logistic regression on gold diff × clock.
- Metrics, overall and per 5-minute bucket: log loss, Brier score, AUC, expected calibration error (ECE), reliability plot.
- **Target:** at least 5% lower log loss than the baseline on the holdout. If the target is missed,
  serve the baseline and say so in the eval report.

## M2 · Lane matchup (counters)

- Observation: one lane per game, my champion vs enemy champion in the same inferred role.
- Outcomes: game won (binary) and gold diff at 15:00 (continuous).
- Model: L2-regularised logistic regression (and ridge for GD15).
  - Features: champion×role main effects + matchup interaction term, with patch-decay weights.
  - The pooled main effects lend strength to sparse matchups.
- Competitor: an empirical-Bayes table (beta-binomial prior = champion's role win rate).
- Serve whichever wins on holdout log loss (decision recorded as a new D-N).
- **Counter score** = shrunk P(win) blended with standardised GD15. Shown with an 80% interval and n;
  `low data` when n < 10.

## M3 · State index (similar pro situations)

- Standardised state vectors per team-frame; brute-force numpy kNN restricted to the same clock ±60 s.
- 220k rows × ~15 features, so a query takes milliseconds with no extra library.
- Output: k = 50 nearest pro states, their games, what happened next, final results.

## M4 · Action value (the if/then branches)

- **Macro actions** in the 3 minutes after t, derived from events:
  - take dragon, take grubs, take Herald, take Baron;
  - plates/tower in top, mid or bot;
  - won a skirmish (kill diff ≥ +2);
  - reset/farm (none of the above).
- **ΔWP(action | state)** = mean of [M1(t+3 min) − M1(t)] over the M3 neighbours that took that action.
  - 90% bootstrap interval, resampling by series.
  - Shown only when n ≥ 15.
- **Triggers** for branches:
  - kill or death in lane X before 10:00;
  - first dragon lost;
  - gold diff crosses ±1,000.
  
  Each trigger maps to a next-action table: "after a top-lane kill before 10:00, pros took plates in
  58% of cases (ΔWP +4.1%, n = 212)" (illustrative format; real numbers come from P5).
- **Honesty:** M4 measures what pros did and how it went in similar states. It is not a causal
  effect, and the UI says so.

## M5 · Comp-aware win probability (the evaluation function)

- Factorization machine (FM) in numpy, with no new dependency.
  - Inputs: M1 state features + one-hot champion×role for both teams + a champion × clock-bucket term.
  - Pairwise interactions come from dot products of learned champion embeddings (k ≈ 8), so a
    pair never seen together still gets an estimate from similar champions.
- Logistic loss, L2, early stopping on grouped CV. Calibrated with isotonic regression.
- Gate: it must beat M1 on holdout log loss to be used as the planner's leaf value; otherwise M1 is
  used and the comp effect comes from M2 + power spikes only.
- Side products: duo synergy (bot+support, jungle+mid) and a comp scaling curve (WP by minute at
  even gold) → the "who scales better, crossover minute" verdict.

## M6 · Transition model

The next state after (our action, their response) = mean over M3 neighbours that did that pair.
Fallback to action-only when the pair has n < 15 (flagged). Used only by the planner (P6).

## M7 · Opponent policy

- P(action | state, team): multinomial logistic on state features + team embedding.
- Shrunk to the league-wide policy by the team's n, so a team with few games looks league-average.
- Metric: holdout log loss vs the league-average policy.
- Feeds the planner's expected replies and the dossier ("in this state they take dragon 64% of the time").

### M7 as a behaviour policy for any team (Turnaround)

- M7 is fit for every team, ours included, because decision evaluation needs calibrated propensities π(a | s, team).
- A Dirichlet state-bucket table mirrors it for instant per-game updates (`08-turnaround.md` §2).
- Propensity calibration gets its own reliability plot in the eval report.

## Decision evaluation: doubly robust (DR)

- V(a) for an option at a state combines the outcome model Q(s, a) (M1 after M6) with
  inverse-propensity correction from M7, over the M3-matched pro states.
- Overlap guard: π ≥ 0.05, n ≥ 15, weights clipped at 20.
- Regret = best supported V − V(taken action). Bootstrap interval by series.
- Used by the planner (options) and by Turnaround (why we lost). Full formula: `08-turnaround.md` §4.

## Bayesian updates after one game (Turnaround)

| Belief | Update |
|---|---|
| Opponent and "us" policy tables | Dirichlet counts per state bucket × action; game weight 3 (same series) / 2 (same patch) / 1 |
| Draft priors | Beta/Dirichlet per slot and game number |
| Loss signatures | Beta intervals on recurring loss causes across our recent losses |

Heavy models are refreshed locally, champion–challenger (D-55).

## Planner backtest

On held-out games, compare matched states where the team's actual next 9 minutes followed the
planner's line against those that did not: the WP change gap with a bootstrap interval. It is reported
as a sanity signal, not proof of effect.

## Item clock (statistical, not trained)

- Timing quantiles for each completed item per champion + role, and top 3 build paths (P4).
- Gold curve per role: p25/p50/p75 `total_gold` per minute.
- **On track?** Compare the user's gold + clock with the p50 purchase time and the item cost (Data Dragon).
- **Minutes to afford** = (cost − current gold) ÷ that role's median gold rate at the current minute.
- **Counter items vs enemy B:** smoothed lift P(item | vs B) / P(item | role), min support 8, with the
  Data Dragon item text to explain why.

## Ultimates, map and jungle (statistical)

- Ultimates: first R clock, R casts per game, share of R casts within 30 s of an objective or kill.
- Heatmaps: 500-unit hexbin of kills and deaths per champion × role × phase (0–6, 6–14, 14–20, 20+ min).
- Jungle: order of the first three camps (start side), and first gank lane and time.

## Licence limits

Models train and run only inside this project, during the hackathon. Files live in `var/models/`:
never committed, uploaded or used after the hackathon (data licence 3(d)).

## Evaluation output

`uv run stratejaiz eval` writes `docs/eval/<date>-models.md`. It contains metric tables, the
reliability-plot data (aggregate numbers only), and the M2 winner. The report holds aggregates only,
no raw rows.
