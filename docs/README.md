# docs

| Doc | What |
|---|---|
| [00-overview.md](00-overview.md) | Problem, users, features → data → phase, scope, success criteria |
| [01-data-contract.md](01-data-contract.md) | GRID fields we use, verified facts, gaps, Data Dragon join, invariants |
| [02-architecture.md](02-architecture.md) | Pipeline, engine modules, tables, API, web, config |
| [03-models.md](03-models.md) | Training: M1–M7 (win probability, lane matchup, state index, action value, comp-aware FM, transition, opponent policy), item clock |
| [04-chess-engine.md](04-chess-engine.md) | Match Prep as a chess engine: pieces, evaluation, opponent-aware search, report |
| [05-rules-and-judging.md](05-rules-and-judging.md) | Official Rules, judging criteria, submission checklist, Riot policy compliance, JetBrains usage plan |
| [06-scrub-timeline.md](06-scrub-timeline.md) | The main view: per-30 s frames (items, gold/level, safe lines, jungler whereabouts, gank risk, decision options) and the schematic map |
| [07-adhoc-ingest-and-review.md](07-adhoc-ingest-and-review.md) | Upload a new game in the hosted app: validation, mergeable gold, S3 state, model registry, data health, post-game review |
| [08-turnaround.md](08-turnaround.md) | After a loss: diagnose (DR decision regret), learn (Bayesian update of them and us), prescribe (revised plan applied to Match Prep) |
| [phases/](phases/) | One doc per phase (P0–P10, plus PA: ad-hoc ingest + review, PR: Riot API enrichment) |
| `eval/` | Model evaluation reports (from P5) |

Status and dates: [`../STATUS.md`](../STATUS.md).
