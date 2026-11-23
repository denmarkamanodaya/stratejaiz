# P5 · Training (the brain)

**Dates:** Dec 12–20 · **Depends on:** P2 (team_frames), P4 · **Detail:** `docs/03-models.md`, `docs/04-chess-engine.md`

## Goal

Calibrated models that turn a game state into win probability, rank counters with pooled
strength, find similar pro situations, and score if/then branches.

## Tasks

1. **Feature build** (`ml/features.py`): team × 30 s state vectors from `team_frames`; label = won;
   group key = series id; patch-decay weights.
2. **M1 win probability:** monotonic `HistGradientBoostingClassifier` + isotonic calibration;
   baseline logistic on gold diff × clock. GroupKFold (5) for tuning; holdout = patches 16.7+.
3. **M2 lane matchup:** L2 logistic (won) + ridge (GD15) on champion×role effects + matchup term. Compared with the P4 shrunk table on holdout; the winner is served (record a D-N).
4. **M3 state index:** standardised vectors, saved as one `.npz` per minute bucket; numpy kNN (k = 50, ±60 s).
5. **M4 action value:**
   - Macro actions labelled for the 3 minutes after each frame: dragon, grubs, Herald, Baron, plates/tower top/mid/bot, skirmish won (+2 kills), reset/farm.
   - ΔWP per action over M3 neighbours, with a 90% bootstrap interval resampled by series; n ≥ 15 to show.
   - Trigger tables: kill/death per lane before 10:00, first dragon lost, gold diff crossing ±1,000.
6. **M5 comp-aware win probability (the evaluation function):**
   - Factorization machine in numpy: M1 state features + both comps.
   - Champion×role embeddings (k ≈ 8) with pairwise terms for ally synergy and enemy matchups, plus a champion × clock term for scaling.
   - Logistic loss, L2, early stopping on grouped CV.
   - Must beat M1 on holdout log loss, or the planner falls back to M1 (recorded as D-N).
   - The same FM pair terms give duo synergy (bot+support, jungle+mid) for the draft board.
7. **M7 policy for any team** (opponents and ours; the behaviour policy for DR, `08-turnaround.md`):
   - P(action | state bucket, team): a multinomial logistic on state features + team embedding, shrunk to the league-wide policy by the team's n.
   - Calibrated (reliability plot).
   - Mirrored as a Dirichlet state-bucket table for instant per-game updates.
   - Plus player-habit tables from P4.
   - Validated by holdout log loss vs the league-average policy.
8. **Power-spike WP bumps:** fill `power_spikes` WP bumps from M1 residuals around each spike.
9. **Draft model (stretch):** P(win) from the 10 champions + roles + Fearless game number, as an L2
   logistic on champion×role effects + lane matchup terms. Shown only if it beats a 50% baseline on holdout.
10. **Eval:** `stratejaiz eval` writes `docs/eval/<date>-models.md` (aggregates only).
11. **Artefacts:** `var/models/` (joblib/npz), never committed (licence 3(d)).

## Exit criteria

- M1 holdout log loss at least 5% better than the baseline; ECE reported; reliability-plot data saved.
- M2 winner chosen on holdout and recorded.
- M5 vs M1 and M7 vs league-average compared on holdout and recorded; the winners are served.
- M3 query < 10 ms; M1/M2 inference < 5 ms.
- M4 sanity: taking Baron has positive ΔWP in > 90% of states where it applies; reset/farm has ΔWP near 0.
- Unit tests: feature build on synthetic frames; no series appears in both train and test.

## Risks

| Risk | Mitigation |
|---|---|
| Overfitting to small data | Regularisation, monotonic constraints, grouped CV, holdout by patch |
| Confounding in M4 (strong teams take more objectives) | State matching via M3; present as association with n and interval |
