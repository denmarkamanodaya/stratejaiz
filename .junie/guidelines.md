# Junie guidelines for stratejaiz

The project rules live in one place: [`CLAUDE.md`](../CLAUDE.md) at the repo root. Read it before
any task and follow it. This file does not copy those rules; it only adds what is specific to Junie.

## Before every task

1. Read `CLAUDE.md`, then the phase doc the task belongs to (`docs/phases/`).
2. Read `MEMORY.md` for the decisions (D-numbers) that apply.

## Hard limits (details in `CLAUDE.md`)

- Never commit, copy or print GRID data. Read it only through `STL_DATA_DIR`; derived output goes
  to `var/` (git-ignored).
- Stay inside the task scope you were given. List anything else as a follow-up.
- Never add a dependency, a git remote, or push. Ask the owner.
- Run the gates before you finish: `uv run pytest`, `uv run ruff check`, `uv run ruff format --check`
  (web: `tsc --noEmit` and `vite build`).

## After every task

Add one entry to [`docs/jetbrains-log.md`](../docs/jetbrains-log.md): date, tool (Junie), task,
result, and what was fixed after review.
