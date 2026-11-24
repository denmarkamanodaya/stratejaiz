"""Opponent thesis (D-135, docs/design/story-upgrades-mock.html, upgrade 1). Pure.

One sentence and up to three chapters (laning 0-14, mid game 14-20, late 20+) built from the
opponent insight cards: per phase, the highest-scoring card with 10+ games and a clear effect.
The sentence joins fixed phrases picked by the card's category and direction, so every claim is
a card the coach can open (hard rule 3: no number is written that the engine did not compute).
"""

from __future__ import annotations

from typing import Any

MIN_N = 10
MIN_SCORE = 0.3  # below this a phase has nothing worth a chapter
CHAPTERS = (("laning", "0-14 min"), ("mid", "14-20 min"), ("late", "20+ min"))
PHASE_OF_KIND = {"dragon": "laning", "herald": "laning", "baron": "late", "snowball": "late"}
# (category, value above its baseline?) -> phrase about them; {phase} and {element} come from the
# card (fights carry their phase, dragon cards their element).
PHRASE = {
    ("Dragons", True): "fight for {element} drakes",
    ("Dragons", False): "give up {element} drakes",
    ("Herald", True): "play around Herald",
    ("Herald", False): "skip Herald",
    ("Teamfights", True): "win {phase} fights",
    ("Teamfights", False): "lose {phase} fights",
    ("Comebacks", True): "come back from behind",
    ("Comebacks", False): "rarely come back from behind",
    ("Snowball", True): "close out leads",
    ("Snowball", False): "let leads slip",
    ("Baron", True): "push hard with Baron",
    ("Baron", False): "push little with Baron",
}
FIGHT_PHASE = {"laning": "laning", "mid": "mid-game", "late": "late"}


def _phase(card: dict[str, Any]) -> str | None:
    return card.get("phase") or PHASE_OF_KIND.get(card["kind"])


def _phrase(card: dict[str, Any]) -> str | None:
    up = card["value"] > card["baseline"]
    text = PHRASE.get((card["category"], up))
    if not text:
        return None
    return text.format(
        phase=FIGHT_PHASE.get(card.get("phase") or "", ""), element=card.get("element", "")
    )


def _sentence_case(text: str) -> str:
    return text[:1].upper() + text[1:]


def thesis(name: str, cards: list[dict[str, Any]]) -> dict[str, Any] | None:
    """The thesis for one opponent, or None when no phase has a clear, well-sampled finding."""
    chapters = []
    for phase, label in CHAPTERS:
        pool = [
            c
            for c in cards
            if _phase(c) == phase
            and (c["n"] or 0) >= MIN_N
            and c.get("raw_score", c["score"]) >= MIN_SCORE
            and _phrase(c)
        ]
        if not pool:
            continue
        best = max(
            pool, key=lambda c: (c.get("certainty") == "clear", c.get("raw_score", c["score"]))
        )
        up = best["value"] > best["baseline"]  # in every category, higher is better for them
        chapters.append(
            {
                "phase": phase,
                "label": label,
                "title": _sentence_case(_phrase(best) or ""),
                "phrase": _phrase(best) or "",
                "headline": best["headline"],
                "n": best["n"],
                "low_data": best["low_data"],
                "tone": "them" if up else "us",
                "card_id": best["id"],
                "certainty": best.get("certainty"),
            }
        )
    if not chapters:
        return None
    parts = [c.pop("phrase") for c in chapters]
    joined = parts[0] if len(parts) == 1 else f"{', '.join(parts[:-1])} and {parts[-1]}"
    return {"text": f"{name} {joined}.", "chapters": chapters}
