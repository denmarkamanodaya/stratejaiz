# JetBrains usage log

Evidence for the hackathon's JetBrains requirement and the `AI_SHOWCASE.md` bonus file
(`docs/05-rules-and-judging.md`). Add one row each time a JetBrains tool does real work:
PyCharm, Junie, JetBrains AI (including the Claude Agent in AI chat) or JetBrains Air.

Other AI tools (Claude Code CLI, Claude API) are disclosed in `AI_SHOWCASE.md`, not logged here.

| Date | Tool | Task | Result | Fixed after review |
|---|---|---|---|---|
| 2026-11-23 | PyCharm (owner) | Project setup: interpreter set to the project `.venv`; module excludes for `var/`, `web/node_modules`, `.pytest_cache`, `.ruff_cache`; duplicate module file removed; secret scan of `.idea/` and `.junie/` | Indexing skips derived data; `pytest` run configuration passes inside PyCharm | Stale `src` source root still listed in `stratejaiz.iml` (harmless) |
| 2026-12-27 | PyCharm debugger (operated by Claude through screen control, at the owner's request) | Checked the new Fearless view: breakpoint at the return of `draft_shift()`, `serve` in debug mode, one request for one opponent | The biggest drop in the `changes` list matched the raw pick rows for that champion. The raw rows were checked with a separate polars query, not in PyCharm | No code change. Sorting the DataFrame in Data View closed the debug connection both times it was tried |
| 2026-12-27 | PyCharm HTTP Client (operated by Claude through screen control, at the owner's request) | Ran every request in `api-requests/`, including a new one for `GET /v1/draft/shift/{team}` | 16 of 16 returned 200; the Fearless response matched the debugger values | Team ids moved to a git-ignored private environment file |
| 2026-12-27 | Junie in PyCharm, run through the JetBrains Air plugin (model GPT-6.1 Terra; prompts drafted with Claude, sent by the owner) | Draft screen was wider than the window because of the closed drawers | Fixed at the cause: the page's entry animation kept its transform, so the fixed drawer was measured from the page. Sideways scroll at 1440 and 1200 px went from 1,118 px to 0; at 1000 px from 1,092 to the expected 100. The open drawer now meets the window edges | Junie's first fix, `overflow-x: clip`, only hid the problem at 1100 px and wider. A browser check found the drawer gap and the narrow-window scroll, and Junie was sent back to fix the cause |
| 2026-12-27 | Junie in PyCharm, run through the JetBrains Air plugin (model GPT-6.1 Terra; prompt drafted with Claude, sent by the owner) | Two display bugs in Play the plan: the what-if buttons covered the panel title, and three enemy markers covered the timeline as large boxes | Buttons moved to their own row. The enemy markers used the class `th`, which also matched a card style from the scouting report; Junie limited that style to `section.th`. Checked in the browser at 1440 and 1300 px: no overlap, enemy markers 22 px wide like ours, what-if and Close still work | Nothing to fix |
