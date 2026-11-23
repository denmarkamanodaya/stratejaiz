# 07 · Ad-hoc ingest and post-game review

The owner's ask, 2026-11-21: upload new GRID data whenever a game ends and get an analysis
straight away. Judges must be able to run the app, so this lives **inside the hosted,
password-protected web app** (D-42, D-51). There is no offline mode or desktop build. The local
`uv run stratejaiz demo` stays as a fallback.

**Main purpose:** when the game was a loss, upload triggers **Turnaround** (`08-turnaround.md`): why
we lost, a Bayesian update of what we know about them and us, and a revised plan for the next game.
Any game also gets the Review below.

## Why it matters

In a Fearless Bo3/Bo5, the coach uploads game 1's feed between games. In under a minute they get
the updated Fearless locks, the opponent dossier with that game included, a new Match Prep for
game 2, and a post-game review. That makes stratejaiz a **between-games tool**, not only a
pre-match one.

## 1. Ingest

| Step | Rule |
|---|---|
| Entry points | `POST /v1/ingest`: one `.jsonl.zst` LoL series file, behind the demo password. `POST /v1/ingest/sample`: loads a **held-out series** (kept out of training), so judges can try it with one click. CLI `stratejaiz ingest <files>` locally |
| Size | Request ≤ 6 MB (Lambda Function URL payload limit); the largest file in the dataset is checked in P1 |
| Decompression | Streamed, with a cap on decompressed bytes (decompression-bomb guard) |
| Validation | Envelope keys, `type == actor-action-target` invariant, LoL only (a VALORANT file gets a clear rejection). Unknown event types are tolerated and counted. Filenames are ignored; the key is `seriesId` |
| Rate limit | Per session, to protect the host |
| Idempotency | Key = `seriesId` + content hash. The same file again is a no-op. A newer version of a series (a partial live file, later the full one) replaces the older contribution: subtract the old, merge the new |
| Partial series | Finished games are ingested and unfinished games skipped; Fearless locks for the next game update immediately |
| Compute | The P1/P2 transforms run in memory for that one series → per-game contributions → merged into gold → Match Prep and timeline frames recompute |
| Target | Under **60 s** from upload to updated scouting on the host |

## 2. Mergeable gold (aggregates only on the host)

- Every gold table is stored as **sufficient statistics** that merge by addition:
  - counts, sums, sums of squares;
  - fixed-bin histograms (quantiles are read from the bins);
  - hexbin counts;
  - smoothing inputs (successes, trials) for the shrinkage priors.
- `merge(game_contribution)` updates a table in O(game).
- The host therefore never needs bronze or silver rows. The raw upload is processed in memory and
  discarded; only its aggregate contribution and its own review frames are kept.
- Unit test (P4): `merge(A) + merge(B) == batch(A ∪ B)` for every table.

## 3. Host state

- Gold snapshot versions are kept in a versioned S3 bucket.
- One ingest at a time (single writer, conditional write); reads use the latest version.
- The design is the same on Lambda or on a container host (decided at P7, `docs/05-rules-and-judging.md`).
- Everything (snapshots, review frames, models) is deleted at teardown after the hackathon.

## 4. Models: champion–challenger, refreshed locally

- The host never retrains. Ingest updates stats, dossiers, locks and reviews at once.
- Refresh runs on the owner's Mac (`stratejaiz train`): challengers M1/M5/M7 are trained on all data.
  - A challenger is promoted only if its holdout log loss is no worse than the champion's by more
    than 1% and its calibration (ECE) holds.
  - `var/models/registry.json` records the dataset version (manifest hash), code version and metrics.
  - Promotion = redeploy; rollback = redeploy the previous entry.

## 5. Data health panel

| Signal | Meaning |
|---|---|
| Calibration on new games | Brier score of the served M1 on ingested games vs its eval value |
| New patch | A patch not seen in training: intervals widen and patch weights shift |
| Feature drift | PSI on key state features (gold diff, objective timings) |
| Low data | Keys still under n = 10 after ingest |

## 6. Post-game review (Review mode of the scrub timeline)

Same approved layout (`06-scrub-timeline.md`), with the actual game in place of the plan.

| Panel | Computed |
|---|---|
| WP curve | M1/M5 win probability over the actual game |
| Turning points | Top 5 events by \|ΔWP\| (win probability added, WPA), with clock and players |
| WPA per player | Event ΔWP credited to killers, assists and objective takers (an association, labelled) |
| Plan vs actual | At each decision point: the planner's options vs the action taken and how it went |
| Items and levels vs expected | Per player, minutes ahead of or behind the p50 curves |
| Safe-line breaches | Deaths beyond the computed safe line, by player and phase |
| Objective timing vs habit | Actual takes vs both teams' typical windows |
| Next game (Fearless) | Updated locks and opponent pools left; one click to Match Prep for game N+1 |

Review frames are computed at ingest and stored per game. Export to Markdown/CSV.

## Licence note

The provided GRID data may be used only during the hackathon. During judging, ad hoc is
demonstrated with held-out series from that data. After the hackathon, the tool works on data the
user is licensed for (pro teams have their own GRID access).
