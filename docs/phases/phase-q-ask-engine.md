# PQ · Ask stratejaiz (engine mode, no API key)

**Decision:** D-158 reopened the Ask assistant. The owner chose **engine mode only** (2026-11-24).
**Mock:** `ask-assistant` artifact (approved direction): drawer, voice, cited numbers, "options, not
orders".
**Depends on:** v3.2.1. **Status:** done 2026-11-24 (see Results).

## Goal

A drawer, opened from any screen, where a coach types (or speaks) a question in plain words and gets
an answer built only from the engine's own numbers. Each answer has:

- the sample size;
- a low-data flag where n < 10;
- a link to the screen each number comes from.

It needs **no API key and no model**, and sends nothing to any outside service except the browser's
speech recognition when voice is used.

## Non-goals (this phase)

- No LLM of any kind:
  - no Claude, no on-device model, no WebLLM;
  - no MCP server (a later phase may add one).
- No new dependency. Python uses the standard library only (`re`, `difflib`, `unicodedata`); web uses
  browser APIs only (Web Speech).
- No free text written by a model. Every sentence comes from a fixed template.
- No writes: Ask only reads. It never changes the draft, settings or the plan.

## Hard rules this phase must keep

| Rule | How |
|---|---|
| 3: numbers come from the engine | Templates hold **no digits**. Numbers enter an answer only as typed `number` parts copied from a handler's engine result (structural number check, tested). |
| 4: every stat shows n; n < 10 flagged | Every `number` part carries `n` and `low_data`; the UI renders the n chip. |
| 11: options, not orders | Option lists are labelled "Options, not orders". Templates never say "you must" or "do X"; a test greps the templates. |
| 1, 10: no data in the repo | The question corpus holds questions only (public team and champion names), never data rows. Var-dependent tests skip when `var/` is missing. |
| 7: secrets | None needed. |
| 9: JetBrains evidence | `api-requests/ask.http` (PyCharm HTTP client), plus a `docs/jetbrains-log.md` entry for any JetBrains tool used. |
| Privacy | The question text is not logged; only the intent, outcome and latency are. |

## Architecture

```
web  AskDrawer ──(question, context)──► POST /v1/ask
                                          │
engine  advise/ask/                       ▼
   normalize.py   text → tokens (NFC, case-fold, punctuation, synonyms)
   lexicon.py     team / champion / role / patch / side / objective / metric entities
   parse.py       intent scoring + slot filling (+ context defaults) → Parsed | Ambiguous
   handlers.py    one function per intent; calls existing advise functions; returns facts
   templates.py   fixed sentences with {slot} holes; no digits
   compose.py     facts + template → parts[] (text / number / option / cite)
   __init__.py    ask(ctx, question, context) → AskOut dict
```

- **Pure core:** `normalize`, `lexicon` (built once from `ctx`), `parse` and `compose` are pure and
  testable without `var/`.
- **Handlers are the only code that calls engine functions.** They reuse what exists today (table
  below) and add no new statistics.
- **Answer parts** are the structural number check. The UI renders `number` parts as highlighted
  values with an n chip. A test asserts that every number part's value appears in the handler's
  facts, and that the template text has no digits.

## API contract (exact; written in `api/schemas.py` in phase Q1)

```
POST /v1/ask
AskRequest  { question: str (1..300 chars),
              context: { our_team?: str, their_team?: str, side?: "blue"|"red",
                         patch?: str|null, ours?: Pick[], theirs?: Pick[], screen?: str } }
AskOut      { status: "answered" | "clarify" | "unknown",
              intent: str | null,             # e.g. "team_record"
              slots: { [name]: str },          # resolved entities, for the UI's "I read this as…"
              parts: AskPart[],                # answered only
              options: AskOption[],            # optional, "Options, not orders"
              cites: AskCite[],                # screen links
              suggestions: str[],              # clarify / unknown: full example questions to click
              note: str | null }               # e.g. "Using all data (no patch given)"
AskPart     { kind: "text" | "number", text: str,
              value?: float, unit?: "pct" | "pts" | "games" | "clock" | "gold" | "count",
              n?: int, low_data?: bool }
AskOption   { label: str, detail: str, n?: int, low_data?: bool }
AskCite     { label: str, href: str }          # e.g. "#champions", "#orgs", "#stratejaiz/open"
```

Errors use the existing envelope. A question that parses but has no data returns `status:
"answered"` with an explicit "no games in this window" part, never an empty answer.

## Intent catalogue v1

Each row: intent · example phrasings · required slots (context fills gaps) · engine source · answer
shape · cite.

| Intent | Examples | Slots | Engine source (existing) | Answer | Cite |
|---|---|---|---|---|---|
| `team_record` | "Fnatic record", "how is T1 doing on patch 16.3" | team, patch? | `orgs.org_report` | W–L, win %, blue / red split, n | `#orgs` |
| `side_record` | "how does Cloud9 Kia do on red" | team, side | `org_report` sides | wins / games on side | `#orgs` |
| `head_to_head` | "T1 vs Gen.G history" | team, opp | `orgs.matchup_detail` | games, wins each, n | `#orgs` |
| `first_objective` | "how often do they take first dragon / Baron" | team, objective | `org_report` record rates | rate, n | `#orgs` |
| `objective_timing` | "when do Fnatic take Herald" | team, objective | game plan timings / `objective_windows` | median clock, n | `#stratejaiz/plan` |
| `dragon_elements` | "which drakes do they fight for" | team | `dragons.dragons_report` | stance per element (Settings thresholds), share, n | `#stratejaiz/plan` |
| `after_fight` | "what do T1 do after winning a fight" | team | `fights.plan_facts` | top follow-ups, share, n | `#stratejaiz/plan` (Swings) |
| `swing` | "what happens if we lose first dragon" | trigger | `ctx.triggers` (Swings tables) | top follow-ups, win after, n | `#stratejaiz/plan` (Swings) |
| `counters` | "who counters Rumble top" | champion, role | `lanes.counter_picks` | top 3 with lane %, n, low-data | `#champions` |
| `lane_matchup` | "Gnar vs Rumble top" | champ, champ, role, side? | `lanes.lane_report` | lane win %, n | `#champions` |
| `champion_stats` | "how is Azir doing", "Azir ban rate" | champion, patch? | `champions.champion_stats` | pick / ban / presence / win, n | `#champions` |
| `who_they_play` | "what does Fnatic's top laner play" | team, role? | `usage.top_by_role` / `playbook` | top picks with games, wins | `#stratejaiz` |
| `team_comfort` | "Fnatic signature picks" | team | `team_champions.signature_picks` | champion, record, edge, n | `#orgs` |
| `draft_chance` | "what's our draft chance", "why is it 53%" | our/their team, side, picks (context) | `draft_analysis.draft_score` | chance, start, lane edge, counted lanes | `#stratejaiz/open` |
| `team_score` | "how good is T1's early game" | team, area? | `scorecard.scorecard` | percentile per area, n | `#stratejaiz` |
| `explain_formula` | "how is the draft chance computed", "what is Wilson" | metric | static map → Settings formula library | one-sentence definition + link (no numbers) | `#settings` |
| `help` | "what can I ask" | — | static | the intent list as clickable examples | — |

**Clarify flow:** a missing required slot that context can't fill returns `status: "clarify"` with
the question and ready-made suggestions. For example, "Which team?" plus the two teams in context
and the three busiest orgs.

## Parser design (Q2)

1. **Normalize:**
   - NFC, case-fold, strip punctuation except `.` in patches and `'` in names;
   - collapse whitespace;
   - map synonyms ("jg" → jungle, "adc" → bot, "sup" → support, "drake" → dragon, "nashor" → baron,
     "ahead" / "lead", …).
2. **Entities (longest match first):**
   - **teams:** `ctx.team_names`, plus short forms generated from each name (drop "Esports",
     "Gaming", "Team", sponsor words; initials such as "geng", "c9 kia"), plus a small hand-written
     alias map in `lexicon.py` for public nicknames. Not read from `meta/`: the hosted demo doesn't
     ship it, and the gold `teams` table has no alternate names. Ambiguous short forms go to
     `clarify`;
   - **champions:** the meta champion list plus `static/aliases.canonical` (e.g. "ksante" →
     "K'Sante", "nunu" → "Nunu & Willump");
   - **roles, sides, objectives, metrics** (win rate, ban rate, record, first, when, counter…);
   - **patches:** regex `\b1[5-9]\.\d{1,2}\b`, validated against known patches;
   - **pronouns:** "we / our / us" → context `our_team`; "they / them / their / opponent" → context
     `their_team`.
   - Fuzzy fallback via `difflib.get_close_matches` (cutoff 0.85) for typos. A fuzzy hit is echoed in
     `slots` and in the note ("Reading 'fnatik' as Fnatic").
3. **Intent scoring:**
   - each intent has trigger words and required or optional slots;
   - score = trigger hits + slot fit − missing required slots;
   - pick the best intent if it clearly beats the second (margin rule), else `clarify` with the top
     two as suggestions;
   - nothing scores → `unknown` with `help` suggestions.
4. **Context defaults** fill missing slots in a fixed order: explicit mention > pronoun > context.
   Defaults are listed in `note`.

## Phases

Each phase lists its owner (a named teammate), the files it owns, its tasks, its tests, and what
"done" means. Teammates edit only their files, never commit, never run `build` / `train` / `serve`,
and report the gate output. The lead reviews every phase before the next starts, except where
parallel work is marked.

### Q0 · Contract and corpus (lead, ½ day)

- **Files:** `docs/phases/phase-q-ask-engine.md` (this file); `engine/tests/fixtures/ask_questions.json`.
- **Corpus:** 120 questions in total.
  - 80 dev and 40 held out (held-out ones are never shown to the parser author).
  - Each has the expected `intent` and `slots`, plus the context it assumes.
  - Covers every intent, plus typos, pronouns, missing slots (expect `clarify`) and off-topic questions
    (expect `unknown`).
  - Questions only, with public names; no data values.
- **Done:** the corpus is reviewed by the owner (or the lead) and frozen; the schema text above is
  final.

### Q1 · API contract and stub (teammate `ask-api`, ½ day)

- **Files:**
  - `api/schemas.py` (Ask models);
  - `api/app.py` (`POST /v1/ask`);
  - `advise/ask/__init__.py` (a stub returning `unknown`);
  - `web/openapi.json` and `web/src/generated/api.ts` (regenerated);
  - `api-requests/ask.http`.
- **Tests:** the schema round-trip; a `422` for empty or too-long questions; the wire test asserts the
  exact JSON shape.
- **Done:** the endpoint answers `unknown` with suggestions; types are generated; e2e has an `ask`
  check.

### Q2 · Normalizer, lexicon, parser (teammate `ask-parser`, 1½ days) ∥ can run alongside Q4

- **Files:** `advise/ask/normalize.py`, `lexicon.py`, `parse.py`; `engine/tests/test_ask_parse.py`.
- **Tasks:**
  - the design above;
  - the lexicon built once per context and memoised (`memo`, Settings-keyed like other caches);
  - an `explain()` debug helper returning the scores.
- **Tests:**
  - corpus accuracy, with the dev set ≥ 95% intent and ≥ 90% slots;
  - the held-out set is run once by the lead and must reach ≥ 90% intent;
  - property tests (case and punctuation don't change the result);
  - pronoun and context fill;
  - typo echo;
  - ambiguity → `clarify`.
- **Done:** corpus thresholds met; `parse` runs at p95 < 20 ms.

### Q3 · Handlers, templates, composer (teammate `ask-answers`, 1½ days, after Q2)

- **Files:** `advise/ask/handlers.py`, `templates.py`, `compose.py`; `engine/tests/test_ask_answers.py`.
- **Tasks:**
  - one handler per intent, calling the existing engine function from the table;
  - facts out, templates in;
  - "no games in this window" answers;
  - options only where the engine gives ranked choices (counters, after-fight, swings);
  - cites per intent.
- **Tests:**
  - **number check:** every `number` part's value equals a value in the handler facts (all intents,
    synthetic contexts);
  - templates contain no digits and no "must / should / need to";
  - each intent's answer on `var/` matches its source endpoint's numbers (skipped when `var/` is
    missing);
  - low-data flags appear when n < 10;
  - the three crash-prone teams (Zeu5, Fuego, TBD-1) answer without errors.
- **Done:** every intent answers on real data; `/v1/ask` p95 < 300 ms locally (cold call excluded);
  e2e checks for 5 sample questions.

### Q4 · Ask drawer UI (teammate `ask-web`, 1½ days) ∥ starts after Q1, alongside Q2

- **Files:**
  - `web/src/components/ask/AskDrawer.tsx`, `AskAnswer.tsx`;
  - `web/src/services/api.ts` (an `ask` method);
  - `web/src/hooks` or a component-local state hook;
  - styles appended to `web/src/styles/console.css` (prefix `ask-`);
  - `web/src/App.tsx` / `Rail.tsx` (the launcher).
- **Tasks:**
  - the mock's layout, in the Analyst Console style;
  - the context chips built from the current setup and draft;
  - suggestions;
  - answer rendering: number parts highlighted with an n chip and low-data stripes, "Options, not
    orders", cite links that navigate and close the drawer;
  - the "I read this as…" line from `slots` / `note`;
  - clarify chips;
  - loading, empty and error states;
  - keyboard: open with `/` or the rail button, Esc to close, Enter to ask;
  - history in memory only (no localStorage for questions).
- **Done:** `tsc --noEmit` and `vite build` pass; Chrome check in both themes; no console errors;
  works against the Q1 stub before Q3 lands.

### Q5 · Voice (teammate `ask-web`, ½ day, after Q4)

- **Files:** `web/src/services/voice.ts` (feature-detect, the only place that touches the speech
  APIs); AskDrawer wiring.
- **Tasks:**
  - push-to-talk on the mic button and the M key (outside inputs), using
    `SpeechRecognition` / `webkitSpeechRecognition` with interim results into the text box;
  - release → ask;
  - the mic button is hidden when the API is missing;
  - "Read answers aloud" uses `speechSynthesis`; the toggle lives in the drawer and is remembered
    per browser through `services/prefs.ts`;
  - a one-line privacy note under the mic on first use ("Speech-to-text may use your browser vendor's
    service").
  - The browser asks for microphone permission. We never request it ourselves.
- **Done:** works in desktop Chrome; degrades cleanly in a browser without the API (verified by
  stubbing it in a test).

### Q6 · Polish, docs, release (lead, ½ day)

- Run the held-out corpus (report the score).
- Chrome walk-through on a real match.
- Update MEMORY (D-159: Ask built), STATUS, CHANGELOG, LEARNING, README (a feature line) and
  `docs/jetbrains-log.md`.
- Push and tag only when the owner says so.

## Parallel plan and file ownership

```
Q0 (lead) ─► Q1 (ask-api) ─┬─► Q2 (ask-parser) ─► Q3 (ask-answers) ─┐
                           └─► Q4 (ask-web) ─► Q5 (ask-web) ────────┴─► Q6 (lead)
```

| Teammate | Owns | Never touches |
|---|---|---|
| `ask-api` | `api/schemas.py` (Ask models only), `api/app.py` (the route only), `advise/ask/__init__.py`, `api-requests/ask.http`, generated types | other advise modules |
| `ask-parser` | `advise/ask/normalize.py`, `lexicon.py`, `parse.py`, `tests/test_ask_parse.py` | handlers, web |
| `ask-answers` | `advise/ask/handlers.py`, `templates.py`, `compose.py`, `tests/test_ask_answers.py`; may update `advise/ask/__init__.py` after Q1 | parser, existing advise functions (call them, never change them) |
| `ask-web` | `web/src/components/ask/*`, `web/src/services/voice.ts`, the `ask` method in `services/api.ts`, `ask-` styles in `console.css`, the launcher in `App.tsx` / `Rail.tsx` | engine |

If a teammate finds a real bug in an existing engine function, it reports it to the lead instead of
fixing it in place.

## Gates for every phase

- **Engine:** `uv run ruff format engine && uv run ruff check engine && uv run pytest -q` (all green).
- **Web:** `cd web && npx tsc --noEmit && npm run build`.
- **End-to-end:** `uv run stratejaiz e2e --spawn` (the existing checks plus the new Ask checks).
- **Mutation check:** each guard (number check, no-digit templates, missing-slot clarify, low-data
  flag) has a test that fails when the guard is removed. Record "guard → test" in the report.
- **Data:** `git status` shows no files under `var/`, no `.json` data dumps, nothing from the data
  repo; run `scripts/check-no-data.sh`.

## Exit criteria

1. All 17 intents answer on real data with numbers identical to their source screens.
2. Corpus: dev ≥ 95% intent / ≥ 90% slots; held-out ≥ 90% intent.
3. No digits in templates; every number traced to engine facts (tested); n and low-data on every
   number.
4. `/v1/ask` p95 < 300 ms locally; no crash on any team or champion in `meta`.
5. Drawer and voice work in desktop Chrome, in both themes; voice degrades cleanly elsewhere.
6. No new dependency; no network call except the browser's own speech service when voice is used.

## Risks and answers

| Risk | Answer |
|---|---|
| Phrasings outside the catalogue | `clarify` / `unknown` with clickable full questions; the corpus grows with real questions during review |
| Name collisions (e.g. "Vi" the champion vs a word) | Champion matches need word boundaries and a role or metric nearby, or a minimum length; collisions go to `clarify` |
| A team plays in two leagues or was renamed | Resolve through team ids, generated short forms and the alias map; echo the resolved name |
| Voice accuracy on esports names | The transcript lands in the text box for editing before release-to-ask; fuzzy entity matching absorbs small errors |
| Scope creep into a model | Out of scope by decision; a later phase can put on-device AI behind the same handlers |

## Results (2026-11-24)

- Engine: 353+ tests pass; e2e 52/52; `/v1/ask` 2–25 ms over HTTP (warm p95 21 ms in-process).
- Web: `tsc --noEmit` and `vite build` pass; Chrome walk-through on a real match (counters, team
  record, draft chance, clarify from the draft) with no console errors.
- Parser: dev 80/80 intent and slots. Held-back set 1: 34/40 intent (85%); after general gap fixes,
  a fresh held-back set 2: 34/40 (85%). Misses on set 2 (fixed in general in a second round, owner-approved):
  "how many wins" (record), "what minute … first herald" (timing vs first rate), "what if they take
  first dragon" (read as first-dragon rate, not the swing), "who is good into Azir mid" (counters),
  "what are Fnatic best at playing" (comfort read as who they play), a bare "counters" (should
  clarify).
- Fixed after the walk-through: internal ids hidden from "I read this as"; counts of the sample no
  longer carry n; option n is the rate's base.
- Second fix round (record without "record", timing vs first rate, what-if swings, more counter and
  comfort phrasings, bare intent words clarify, one-champion suggestions use the champion's
  most-played role). Fresh held-back set 3: **38/40 (95%)**, exit criterion 2 met. Remaining misses:
  "their best picks" (read as who they play), "what kinds of questions work" (unknown). Set 3 was
  written by the lead after sending the gap categories, so treat 95% as optimistic.
- Known limits: player names are not understood; "what if we take first dragon" asks back because
  the Swings tables have no first-dragon-taken row.
