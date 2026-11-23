# P10 · Eval, demo, submission

**Dates:** Jan 8–11; submit by **Jan 11 (Perth evening)**. Jan 12 is buffer only; submissions close
**Jan 12, 2027 11:00 PT = Jan 13 03:00 AWST**.
**Category:** 2 (LoL) · Macro Scouting & Draft Management System.
**Rules:** `docs/05-rules-and-judging.md`.

## Submission checklist (Official Rules section 4)

| Item | What we provide |
|---|---|
| Code repository | Public GitHub repo (owner creates the remote and pushes; a separate yes) with all source, assets and run instructions |
| Open-source licence | `LICENSE` (MIT) at the root, detected in GitHub's About section |
| JetBrains evidence | Committed `.idea/` (with run configurations; no `workspace.xml`), `.junie/`, `api-requests/*.http`, `docs/jetbrains-log.md` |
| Working project | **Hosted password-protected demo URL + credentials in the testing instructions** (organisers encouraged it, D-42). Fallback in the README: clone next to the public data repo, `uv sync && uv run stratejaiz demo` → `http://localhost:8000` |
| Text description | Features + every JetBrains tool used and what each did (from `docs/jetbrains-log.md`); other AI tools named honestly |
| Methodology write-up | `docs/methodology.md`: pipeline, role inference, shrinkage, M1–M7, the chess-engine planner, Fearless handling, honesty rules, eval numbers |
| Demo video | Under 3 min, public on YouTube, project shown working end to end. No Riot logos, game footage or copyrighted music. Script: problem (15 s) → Fearless draft → Match Prep (C9 Kia + comp vs an LCS opponent + comp) → best line and alternatives → builds → dossier → export (2 min) → **Turnaround** with a held-out C9 Kia loss: upload → why we lost → revised plan → apply to the next game (40 s) → how it works (25 s) → impact (15 s). Riot boilerplate on the end card |
| Category | 2 (LoL) |
| Bonus: Best AI-Powered Workflow Story | `AI_SHOWCASE.md` at the repo root: how PyCharm, Junie, WebStorm and AI Assistant were used, with log excerpts and before/after examples; optional short video |

## Tasks

1. Run `stratejaiz eval`, including the planner backtest; finalise `docs/eval/` and `docs/methodology.md`.
2. README for judges: what it is, who it is for, requirements, the one-command build, expected
   build time, light-theme screenshots, Riot boilerplate.
3. Record and upload the video; write the Devpost text; write `AI_SHOWCASE.md`.
4. Final leak check: `git ls-files | grep -Ei '\.(zst|jsonl|parquet|sqlite|duckdb)$|stl-hackathon-2026-grid-starter'` prints nothing; no `var/`, `.env`, model files or notebook outputs with data in history.
5. Fresh-clone test of the README steps in a temp folder.
6. Final redeploy of the hosted demo; log in with the judges' credentials from a private browser window and walk the full flow.
7. Owner creates the public repo and pushes (separate yes); submit on Devpost; keep everything available until Feb 3, 2027 15:00 PT.
8. After the hackathon ends: tear down the hosted demo and delete its stored tables and models (data licence section 6).

## Exit criteria

- Every checklist row is done, and the submission is confirmed on Devpost by Jan 11.
- A fresh clone + `uv run stratejaiz demo` works in a clean folder.
- The hosted demo answers behind its password, with the full flow working, on submission day.
