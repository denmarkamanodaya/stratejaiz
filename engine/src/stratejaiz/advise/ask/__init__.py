"""Ask stratejaiz, engine mode (PQ, D-158): plain-words questions answered from engine numbers only.

No model and no API key. The plan is `docs/phases/phase-q-ask-engine.md`; the wire shape is
`AskRequest` / `AskOut` in `api/schemas.py`. The package is built in phases:

- `normalize.py` (Q2): text to tokens (NFC, case-fold, punctuation, synonyms).
- `lexicon.py` (Q2): team, champion, role, patch, side, objective and metric entities, built once
  per context.
- `parse.py` (Q2): intent scoring and slot filling, with context defaults.
- `handlers.py` (Q3): one function per intent; the only code that calls engine functions.
- `templates.py` (Q3): fixed sentences with `{slot}` holes and no digits.
- `compose.py` (Q3): facts plus a template become typed parts (text / number / option / cite).

`ask` runs parse -> handler -> compose. `clarify` and `unknown` pass straight through with their
suggestions. Ask only reads, and the question text is never logged.
"""

from __future__ import annotations

from typing import Any

from stratejaiz.advise.ask.compose import compose as compose_answer
from stratejaiz.advise.ask.handlers import answer_facts
from stratejaiz.advise.ask.lexicon import lexicon_for
from stratejaiz.advise.ask.parse import HELP_SUGGESTIONS
from stratejaiz.advise.ask.parse import parse as parse_question

# One full example question per intent family (team, objectives, champions, draft, help).
SUGGESTIONS: tuple[str, ...] = HELP_SUGGESTIONS


def ask(ctx: Any, question: str, context: dict[str, Any]) -> dict[str, Any]:
    """Answer one question from engine numbers only.

    `ctx` is the loaded advice context, `question` the raw text (1..300 chars, never logged) and
    `context` the on-screen setup (`AskContext` as a dict: team ids, side, patch, picks, screen).
    Returns an `AskOut`-shaped dict.
    """
    context = context or {}
    parsed = parse_question(lexicon_for(ctx), question, context)
    if parsed["status"] != "answered" or parsed["intent"] is None:
        return {
            "status": parsed["status"],
            "intent": parsed["intent"],
            "slots": parsed["slots"],
            "parts": [],
            "options": [],
            "cites": [],
            "suggestions": list(parsed["suggestions"] or SUGGESTIONS)[:10],
            "note": parsed["note"],
        }
    facts = answer_facts(ctx, parsed["intent"], parsed["slots"], context)
    return compose_answer(parsed, facts, parsed["note"])
