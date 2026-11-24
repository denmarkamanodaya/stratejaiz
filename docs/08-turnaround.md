# 08 · Turnaround: from a lost game to a plan that wins the next one

The owner's goal, 2026-11-21: "the game ended in a defeat → upload the new GRID data →
train/analyse → new suggestions (techniques, moves and so on) so it can be turned into a win."

Turnaround runs automatically when an uploaded game (`07-adhoc-ingest-and-review.md`) is a loss for
the selected team. It takes under 60 s, in three steps:

```
upload lost game ─► 1 Diagnose ─► 2 Learn ─► 3 Prescribe ─► revised plan for the next game
                    why we lost   Bayesian   draft + planner   (scrub timeline, "Apply to
                                  update     + builds re-run    Match Prep", plan diff)
```

The target is the next game against the same opponent: the next game of a Fearless series, or the
next meeting.

## 1. Diagnose: why we lost

| Analysis | Method | Example output |
|---|---|---|
| Turning points | Win probability added (WPA): \|ΔWP\| per event from M1/M5 over the actual game | Top 5 moments with clock, players, ΔWP |
| **Decision regret** | At each decision point: DR-estimated value of each supported option minus the value of the action taken (§4) | "14:30 contested Herald (ΔWP −6.1%). Pros in this state who traded for dragon averaged +1.8% (n 74, DR)" |
| Draft and comp | M5 pre-game WP; comp scaling curves; Fearless context | "Draft started at 44%: their comp out-scaled ours after 22:00" |
| Power-spike misuse | Fights taken inside their spike windows vs ours | "3 of 4 lost fights were in their spike window, 10:50–13:00" |
| Lane phase | Items/levels vs expected p50; deaths past safe lines; gank-risk exposure | Per player: minutes behind, breaches |
| Objective trades | Takes vs both teams' windows; contested outcomes | "Lost 3/3 grubs contests to their jungler + mid" |
| Their surprises | This game vs their dossier; flagged when an action's likelihood under their prior is < 10% | "Invaded at 1:30: seen in 2 of 38 prior games" |

## 2. Learn: what "training" means after one game

One game cannot retrain a model meaningfully, and retraining on it would overfit. Instead, beliefs
update instantly by **Bayesian updating with partial pooling**. The game is weighted strongly where
it is most relevant and shrunk toward history where evidence is thin.

| Belief | Update rule |
|---|---|
| Opponent policy (their M7 table) | Dirichlet-multinomial counts per state bucket × macro action. Weight w = 3 for the same series, 2 for the same patch, else 1. Posterior = (league prior → their history) + w × this game |
| Opponent draft priors | Beta/Dirichlet counts per draft slot and game number; Fearless locks from the games played |
| **"Us" dossier** (new) | The same tables for our own team: our habits, so the planner knows what we tend to do |
| **Loss signatures** (new) | Recurring causes across our recent losses: counts with Bayesian (Beta) intervals, e.g. "top dies past the safe line 3:00–6:00 in 4 of the last 5 losses (interval 38–96%)" |
| Stats | Mergeable gold merge (`07` §2) |

Heavy models (M1, M5, the full M7) are not retrained on the host. They are refreshed
champion–challenger on the owner's Mac and redeployed (D-55). The data health panel says when a
refresh is due, for example after a new patch or a calibration drop.

## 3. Prescribe: the revised plan

| Output | How it is computed |
|---|---|
| Draft adjustments (Fearless-aware) | `draft_board` re-run with the updated opponent priors and the locks from games played: bans aimed at what beat us, counters to their likely remaining picks, comps whose spike windows dodge theirs |
| Revised game plan | Planner re-run with the updated opponent policy, and our loss signatures added as constraints. The new best line steers away from the regret moments ("at 6:00 cede grubs; take bot plates + dragon instead") |
| Player adjustments | Tighter safe line where breaches happened; item-timing targets where a player fell behind; ward/cover timings against the jungle path they used |
| Counterfactual replays | For each top regret moment: the best supported alternative with DR ΔWP, n and interval, linked to that minute on the timeline |
| Plan diff | What changed vs the plan used for the lost game: draft, decision points, safe lines, builds |

## 4. Decision evaluation: doubly robust off-policy estimates

"What would have happened if we had done Y instead of X" is answered from observational pro data
with a **doubly robust (DR) estimator**, the standard method in off-policy evaluation.

- **Outcome (on the change, D-156):** Δᵢ = M1(sᵢ at t + 3 min) − M1(sᵢ at t): each matched
  state's own change in win chance (the 0/1 result when its game ended sooner).
- **Outcome model:** Q(sᵢ, a) = a per-action linear fit of Δ on logit(M1 at sᵢ), refitted in every
  bootstrap replicate.
- **Behaviour policy:** π(a | s, team) = M7 propensities (calibrated, for any team).
- **Estimate:** for option a at state s, over the matched pro states i (M3 neighbours, k = 300):

  V_Δ(a) = mean over i of [ Q(sᵢ, a) + 1[aᵢ = a] / π(a | sᵢ) × (Δᵢ − Q(sᵢ, a)) ]
  value(a) = M1(s) + V_Δ(a), clipped to [0, 1]; Δ win shown = value(a) − M1(s)

  Working on the change keeps the gap between the neighbours' win chance and the query state's out
  of Δ win (audit H8). The estimate stays correct if either the outcome model or the propensities
  are right, hence "doubly robust". `neighbour_distance` reports how far the matched states are.
- **Overlap guard:** an option is shown only if π(a | s) ≥ 0.05 and n ≥ 15. Weights are clipped at
  20. Otherwise it is listed as "not enough evidence".
- **Regret** at a decision point = max over supported a of V(a) − V(taken action).
- **Interval:** bootstrap by series (90%).

## UI: Turnaround mode (approved layout)

- The Plan / Review toggle gains **Turnaround**.
- Panels:
  - **Why we lost** (top 3 causes with ΔWP);
  - **What they did** (confirmations and surprises);
  - **What to change** (draft, early game, players, decision points).
- **Apply to Match Prep** opens the revised plan in the scrub timeline for the next game; changed items are highlighted (plan diff).
- The narration (P9) writes a one-page **turnaround brief** from these numbers only. Export Markdown/CSV.

## Honesty and policy

- Counterfactuals are estimates from similar pro states, not guarantees. Every one shows its
  estimator (DR), n and interval.
- Unsupported actions are never recommended.
- Wording is options with evidence, never orders (Riot policy, D-33).
- Only aggregates live on the host (D-53).
- With one loss, the update moves beliefs; it does not overturn a long history. Weights and shrinkage are shown on hover.
