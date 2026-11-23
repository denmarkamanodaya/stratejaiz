# JetBrains usage log

Evidence for the hackathon's JetBrains requirement and the `AI_SHOWCASE.md` bonus file
(`docs/05-rules-and-judging.md`). Add one row each time a JetBrains tool does real work:
PyCharm, Junie, JetBrains AI (including the Claude Agent in AI chat) or JetBrains Air.

Other AI tools (Claude Code CLI, Claude API) are disclosed in `AI_SHOWCASE.md`, not logged here.

| Date | Tool | Task | Result | Fixed after review |
|---|---|---|---|---|
| 2026-11-23 | PyCharm (owner) | Project setup: interpreter set to the project `.venv`; module excludes for `var/`, `web/node_modules`, `.pytest_cache`, `.ruff_cache`; duplicate module file removed; secret scan of `.idea/` and `.junie/` | Indexing skips derived data; `pytest` run configuration passes inside PyCharm | Stale `src` source root still listed in `stratejaiz.iml` (harmless) |
