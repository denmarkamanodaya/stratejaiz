# P9 · Claude game plan (narration)

**Dates:** Jan 6–7 · **Depends on:** P7

## Goal

A readable game plan for players, written by Claude from the Match Prep numbers only.

## Tasks

1. Load the `claude-api` skill before writing code. Confirm model ids and pricing there.
2. **Model:** start with `claude-haiku-5-5` (lowest cost). Move to `claude-sonnet-5-5` only if the 10-plan review fails on quality.
3. **Input:** the JSON returned by `/v1/match/prep` (plus `/v1/draft/board` when used). After a loss,
   also `/v1/games/{id}/turnaround`, from which it writes a one-page **turnaround brief**: why we
   lost, what changes, the plan for the next game. Never raw events or rows. Each number carries an id.
4. **Output:** structured JSON (sections → bullet text with cited stat ids), validated with Pydantic.
   Invalid output returns a typed error; there is no best-effort parsing.
5. **Guards:**
   - cached system prompt;
   - `max_tokens` and a timeout;
   - kill switch `NARRATE_ENABLED`;
   - response cache keyed by input hash;
   - user text kept in the user turn, never in the system prompt.
6. **Wording:** options and trade-offs ("pros in this state took X 58% of the time, ΔWP +4%"),
   never commands ("you must do X"). Riot policy bars apps that dictate player decisions (D-33).
7. **Number check:** every number in the text must appear in the input JSON; otherwise reject and retry once.
8. **Privacy:** API inputs are not used for model training by default (data licence 4(c) opt-out
   requirement met). Inputs are aggregates only.

## Exit criteria

- 10 sample plans (5 opponents × 2 comp pairs) reviewed by the owner.
- Number check passes 100%.
- Total cost of the review run is logged (expected under US$1).
