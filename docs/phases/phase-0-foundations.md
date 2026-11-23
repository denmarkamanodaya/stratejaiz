# P0 · Foundations

**Dates:** Nov 21–23 · **Depends on:** owner review of docs

## Goal

A runnable empty skeleton, the data guard, the JetBrains evidence trail, and answers to every
Official Rules question, all before any pipeline code.

## Tasks

1. **Python:** `.python-version` → 3.14; `uv python pin 3.14`; rename the project `c9-hackathon` →
   `stratejaiz` in `pyproject.toml`; `src` layout at `engine/src/stratejaiz/`; delete the PyCharm
   sample `main.py`.
2. **Dependencies:** add the approved list (MEMORY.md D-12) with exact pins released at least 7 days
   earlier. Commit `uv.lock`.
3. **Tooling:**
   - `ruff` config (line length 100);
   - `pytest` with `engine/tests/`;
   - CLI skeleton `stratejaiz build|train|eval|serve` (argparse);
   - `config.py` reads env once;
   - `.env.example`.
4. **Data guard:** `scripts/check-no-data.sh` runs the data repo's grep over staged files, installed
   as the git pre-commit hook. `var/` is created by the CLI, never committed.
5. **JetBrains evidence** (requirement: at least one JetBrains tool; committing `.idea`/`.junie` is encouraged):
   - Rename the PyCharm module `.idea/c9-hackathon.iml` → `stratejaiz.iml`.
   - Commit `.idea/` except `workspace.xml` and `shelf/` (already in `.gitignore`).
   - `.junie/guidelines.md`: a short pointer to `CLAUDE.md` plus the hard rules (one source, no copy).
   - `docs/jetbrains-log.md`: dated entries (tool, task, what it did, time saved). It feeds the
     submission text and the bonus case study.
6. **LICENSE:** MIT at the repo root (owner confirms the licence choice). It covers our code only;
   the GRID data is not in the repo.
7. **Rules follow-ups** (rules read 2026-11-20; summary in `docs/05-rules-and-judging.md`):
   - The owner sends the written clarification request to the organisers. It asks about:
     - a login-protected hosted demo with aggregate stats;
     - champion names as text in the demo video;
     - whether Riot Developer Portal registration is needed for the hackathon.
   - The owner registers stratejaiz on the Riot Developer Portal if the organisers do not waive it.
   - The owner activates the All Products Pack and AI Ultimate codes (PyCharm Pro, WebStorm, Junie, AI Assistant).
8. **JetBrains run configurations:** `build`, `train`, `eval`, `serve`, `demo`, `pytest`, saved
   under `.idea/runConfigurations/` and committed. `api-requests/` folder for HTTP Client files.
9. **Smoke test:** read the first envelope of one LoL feed through `LocalFeedSource`.

## Exit criteria

- `uv run pytest` green (smoke test); `uv run ruff check .` clean.
- Staging a dummy `x.parquet` is blocked by the hook.
- `git check-ignore` matches `x.zst`, `x.parquet`, `var/a`, `.env`.
- The clarification request is sent; replies are recorded in MEMORY.md as they arrive.
- `docs/jetbrains-log.md` has its first entries (PyCharm project setup, run configurations, first Junie task).

## Risks

| Risk | Mitigation |
|---|---|
| A library lacks Python 3.14 wheels | Check at install time. Polars, numpy, scikit-learn, orjson and pydantic-core have shipped 3.14 wheels; fall back per package, not the whole stack |
| Organisers are slow to answer the clarification request | The default plan (local build, no hosting) needs no answer |
