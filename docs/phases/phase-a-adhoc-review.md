# PA · Ad-hoc ingest, review and Turnaround

**Dates:** Dec 30–Jan 5, run in parallel with P7/P8 by a named teammate · **Depends on:** P1/P2
transforms, P4 mergeable gold, P5 models (M7 as behaviour policy), P6 decision evaluation, P7 API ·
**Design:** `docs/07-adhoc-ingest-and-review.md`, `docs/08-turnaround.md`

## Goal

Upload a finished (or partly finished) series in the hosted app. Within 60 s:
- scouting, Fearless locks and Match Prep update;
- every game gets a review;
- a **lost game gets a Turnaround**: why we lost, the updated beliefs, and a revised plan for the
  next game that can be applied to Match Prep.

## Tasks

1. **Validation** (`ingest/upload.py`): size cap, streamed decompression with a byte cap, envelope
   + invariant checks, LoL only, unknown-type counting, `seriesId` + content-hash key.
2. **In-memory transform:** reuse the P1/P2 functions on one series and emit per-game contributions
   for every gold table.
3. **Merge:** `stats/merge.py` applies or replaces contributions (subtract old, add new) and writes a
   new gold snapshot (local: `var/gold/`; hosted: versioned S3, single writer).
4. **Partial series:** ingest finished games only; recompute `series_draft` locks for the next game.
5. **Review frames** (`advise/review.py`): WP curve, turning points (WPA), WPA per player, plan vs
   actual at decision points, items/levels vs expected, safe-line breaches, objective timing vs
   habit, next-game Fearless state.
6. **Turnaround** (`advise/turnaround.py`, runs when the selected team lost):
   - **Diagnose:** decision regret via `planner/evaluate.py` (DR), draft/comp verdict, power-spike
     misuse, lane-phase deficits, objective trades, their surprises (likelihood under their prior < 10%).
   - **Learn:** Dirichlet/Beta updates of the opponent and "us" policy tables and draft priors
     (weights 3/2/1), and loss signatures with Beta intervals.
   - **Prescribe:**
     - `draft_board` and planner re-run with the updated beliefs, with loss signatures as constraints;
     - player adjustments (safe lines, item timing, ward/cover timings);
     - counterfactual replays per regret moment;
     - plan diff vs the previous plan.
7. **Data health:** Brier on ingested games, new-patch flag, PSI drift, low-n list.
8. **Registry** (`ml/registry.py`, local): champion–challenger promotion gate and rollback by redeploy.
9. **Held-out sample:** pick 3 recent series excluded from training, including **one C9 Kia loss**,
   for `POST /v1/ingest/sample` and the demo storyline.
10. **Endpoints:** `POST /v1/ingest`, `POST /v1/ingest/sample`, `GET /v1/games/{id}/review`,
    `GET /v1/games/{id}/turnaround`, `GET /v1/health/data`; `POST /v1/match/prep` accepts
    `from_game` to apply a Turnaround. Ingest is enabled only when `STRATEJAIZ_MODE=hosted` and the request is authenticated.

## Exit criteria

- Upload → updated scouting + Turnaround in < 60 s on the host; < 20 s locally.
- Re-uploading the same file changes nothing (snapshot hash unchanged).
- Uploading a partial series updates the next game's Fearless locks correctly (synthetic 3-game test).
- `merge(A) + merge(B) == batch(A ∪ B)` for every gold table (property test on synthetic games).
- A VALORANT file and an oversized or corrupt file are rejected with clear messages; the decompression-bomb test passes.
- The review for a held-out game shows all panels with n; turning points match the largest M1 jumps.
- **Turnaround tests:**
  - a synthetic game with one known-bad decision ranks that decision first by regret;
  - the Bayesian update moves the opponent policy toward the observed actions by the expected amount for weight w;
  - unsupported actions never appear as suggestions;
  - the revised plan differs from the old one at the regret moments;
  - "Apply to Match Prep" loads it with the plan diff.
- The host never stores the raw upload (test: the storage listing after ingest has no `.zst` or event rows).
