"""Ask API contract tests (PQ Q1): schema round trip, input bounds and the exact wire shape.

Synthetic only: the Q1 stub never touches tables, so no var/ data is needed.
"""

import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from asgi_client import call
from stratejaiz.advise.ask import SUGGESTIONS
from stratejaiz.api.app import create_app
from stratejaiz.api.schemas import AskOut, AskRequest
from stratejaiz.config import Config

ASK_KEYS = {"status", "intent", "slots", "parts", "options", "cites", "suggestions", "note"}


class EmptyContext:
    """The stub reads nothing from the context."""


def _app():
    return create_app(
        EmptyContext(), Config(Path("."), Path("var"), None, False, False, None, None)
    )


def test_ask_request_round_trips_with_full_context():
    body = {
        "question": "How does Cloud9 Kia do on red side?",
        "context": {
            "our_team": "A",
            "their_team": "B",
            "side": "red",
            "patch": "16.3",
            "ours": [{"role": "top", "champion": "Gnar", "player_id": None}],
            "theirs": [{"role": "top", "champion": "Rumble", "player_id": None}],
            "screen": "orgs",
        },
    }

    parsed = AskRequest.model_validate(body)

    assert parsed.model_dump() == body


def test_ask_request_rejects_unknown_fields():
    with pytest.raises(ValidationError):
        AskRequest.model_validate({"question": "T1 record", "context": {"team": "T1"}})


def test_ask_out_round_trips_an_answered_shape():
    out = {
        "status": "answered",
        "intent": "team_record",
        "slots": {"team": "Fnatic"},
        "parts": [
            {
                "kind": "text",
                "text": "Fnatic won",
                "value": None,
                "unit": None,
                "n": None,
                "low_data": None,
            },
            {"kind": "number", "text": "x", "value": 0.5, "unit": "pct", "n": 8, "low_data": True},
        ],
        "options": [{"label": "Gnar", "detail": "lane edge", "n": 12, "low_data": False}],
        "cites": [{"label": "Orgs", "href": "#orgs"}],
        "suggestions": [],
        "note": "Using all data (no patch given)",
    }

    assert AskOut.model_validate(out).model_dump() == out


def test_empty_question_gets_422_bad_request():
    status, _, raw = call(_app(), "POST", "/v1/ask", {"question": ""})

    assert status == 422
    assert json.loads(raw)["error"]["code"] == "BAD_REQUEST"


def test_question_over_300_chars_gets_422_bad_request():
    status, _, raw = call(_app(), "POST", "/v1/ask", {"question": "a" * 301})

    assert status == 422
    assert json.loads(raw)["error"]["code"] == "BAD_REQUEST"


def test_question_of_exactly_300_chars_is_accepted():
    status, _, _ = call(_app(), "POST", "/v1/ask", {"question": "a" * 300})

    assert status == 200


def test_ask_wire_response_has_exactly_the_contract_keys_and_stub_values():
    body = {"question": "what's the weather", "context": {"our_team": "A", "their_team": "B"}}

    status, _, raw = call(_app(), "POST", "/v1/ask", body)

    assert status == 200
    out = json.loads(raw)
    assert set(out) == ASK_KEYS
    assert out == {
        "status": "unknown",
        "intent": None,
        "slots": {},
        "parts": [],
        "options": [],
        "cites": [],
        "suggestions": list(SUGGESTIONS),
        "note": None,
    }


def test_stub_suggestions_are_full_questions_without_digits():
    assert 3 <= len(SUGGESTIONS) <= 10
    for q in SUGGESTIONS:
        assert q.endswith("?")
        assert not any(ch.isdigit() for ch in q)
