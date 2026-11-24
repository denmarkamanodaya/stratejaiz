"""Ask parser (PQ Q2): a question plus the on-screen context become an intent and slots.

Pure and stdlib only. Steps (plan: `docs/phases/phase-q-ask-engine.md`, Parser design):

1. `normalize.tokens` turns the question into tokens.
2. Entities, longest match first: teams, champions, metrics (consumed, so their words don't
   count as keywords), then roles, sides, objectives, areas, patches and pronouns. Unknown tokens
   try a fuzzy match, echoed in the note ("Reading 'fnatik' as Fnatic").
3. Every intent is scored: keyword hits + slot fit - missing required slots. The best intent
   wins only if it beats the second by `MARGIN`; else the answer is `clarify` with both as
   suggestions. Below `MIN_SCORE` the question is `unknown`.
4. Slots fill in a fixed order: explicit mention > pronoun ("we" -> our team, "they" -> their
   team) > context. Defaults taken from the context are listed in the note. A required slot that
   nothing fills makes the answer `clarify`, with ready-made questions to click.

`parse` returns a dict: status, intent, slots (canonical names; teams as names plus `team_id` /
`opp_id`), note and suggestions. `explain` returns the same plus tokens, entities and scores.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from stratejaiz.advise.ask.lexicon import (
    AREA_PHRASES,
    COMMON_WORD_CHAMPIONS,
    METRIC_PHRASES,
    OBJECTIVES,
    ROLES,
    SIDES,
    Lexicon,
)
from stratejaiz.advise.ask.normalize import tokens

MIN_SCORE = 3.0  # below this, no intent is meant: `unknown`
MARGIN = 1.0  # the best intent must beat the second by this much, else `clarify`
_PATCH = re.compile(r"^1[5-9]\.\d{1,2}$")

OUR_WORDS = frozenset({"we", "our", "us", "ours", "my", "ourselves"})
THEIR_WORDS = frozenset({"they", "them", "their", "theirs", "opponent", "opponents", "enemy"})
SLOT_NAMES: tuple[str, ...] = (
    "team",
    "opp",
    "side",
    "patch",
    "objective",
    "champion",
    "champion2",
    "role",
    "trigger",
    "area",
    "metric",
)


@dataclass(frozen=True)
class Intent:
    """One intent: keyword weights, multi-word phrase weights and its slots."""

    name: str
    words: dict[str, float]
    required: tuple[str, ...] = ()
    optional: tuple[str, ...] = ()
    phrases: dict[str, float] = field(default_factory=dict)


_TEAM_RECORD_WORDS = {"record", "winrate", "doing", "results", "form", "season", "standings"}

INTENTS: tuple[Intent, ...] = (
    Intent(
        "team_record",
        {
            **dict.fromkeys(_TEAM_RECORD_WORDS, 3.0),
            "stats": 2,
            "win": 2,
            "games": 1,
            "perform": 2,
            "performing": 2,
        },
        ("team",),
        ("patch",),
        phrases={"how many games": 2, "how many win": 2},
    ),
    Intent(
        "side_record",
        {"record": 1, "winrate": 1, "doing": 1, "play": 1, "do": 0.5, "how": 0.5, "win": 0.5},
        ("team", "side"),
    ),
    Intent(
        "head_to_head",
        {"vs": 2, "h2h": 3, "against": 2, "history": 2, "series": 1, "done": 0.5},
        ("team", "opp"),
    ),
    Intent(
        "first_objective",
        {"first": 2, "rate": 1, "often": 1, "usually": 0.5, "get": 0.5, "take": 0.5},
        ("team", "objective"),
    ),
    Intent(
        "objective_timing",
        {
            "when": 3,
            "time": 3,
            "timing": 3,
            "clock": 3,
            "fast": 3,
            "quickly": 3,
            "minutes": 3,
            "usual": 1,
            "usually": 1,
            "take": 0.5,
        },
        ("team", "objective"),
        phrases={"what minutes": 2, "how early": 2, "how late": 2},
    ),
    Intent(
        "dragon_elements",
        {
            "element": 3,
            "soul": 3,
            "priorities": 3,
            "priority": 2,
            "prioritize": 3,
            "elemental": 3,
            "infernal": 3,
            "ocean": 3,
            "mountain": 3,
            "cloud": 3,
            "hextech": 3,
            "chemtech": 3,
            "which": 1,
        },
        ("team",),
        phrases={"fight for": 3, "give up": 2, "contest": 1},
    ),
    Intent(
        "after_fight",
        {
            "after": 2,
            "followup": 2,
            "ace": 2,
            "fight": 1.5,
            "teamfight": 1.5,
            "skirmish": 1.5,
            "win": 0.5,
            "happens": 0.5,
        },
        ("team",),
        phrases={
            "win a fight": 3,
            "win the fight": 3,
            "win a teamfight": 3,
            "win the teamfight": 3,
            "win fight": 3,
            "win teamfight": 3,
        },
    ),
    Intent("swing", {"if": 1, "happens": 1, "then": 0.5}, ("trigger",)),
    Intent(
        "counters",
        {"counter": 3, "beats": 3, "beat": 3, "answer": 3, "against": 2, "best": 1, "into": 0.5},
        ("champion", "role"),
        phrases={
            "good against": 3,
            "strong against": 3,
            "what wins": 2,
            "pick against": 2,
            "pick into": 2,
            "good into": 3,
            "strong into": 3,
        },
    ),
    Intent(
        "lane_matchup",
        {"vs": 2, "into": 2, "against": 2, "matchup": 3, "lane": 1},
        ("champion", "champion2", "role"),
        ("side",),
    ),
    Intent(
        "champion_stats",
        {
            "banrate": 3,
            "pickrate": 3,
            "winrate": 3,
            "presence": 3,
            "doing": 3,
            "stats": 3,
            "pick": 2,
            "ban": 2,
            "meta": 2,
            "popular": 2,
            "contested": 2,
            "lot": 1,
            "often": 1,
            "strong": 1,
        },
        ("champion",),
        ("patch",),
        phrases={"how is": 1.5, "how does": 1},
    ),
    Intent(
        "who_they_play",
        {
            "play": 2,
            "plays": 2,
            "playing": 2,
            "pick": 2,
            "pool": 3,
            "champions": 2,
            "laner": 2,
            "usual": 1,
            "usually": 1,
            "main": 1,
        },
        ("team",),
        ("role",),
    ),
    Intent(
        "team_comfort",
        {
            "signature": 4,
            "comfort": 4,
            "pocket": 4,
            "specialty": 4,
            "favourite": 3,
            "favorite": 3,
            "strongest": 3,
            "best": 1,
            "champions": 1,
        },
        ("team",),
        phrases={"best on": 3, "good on": 3, "best at": 3, "best champions": 2},
    ),
    Intent(
        "draft_chance",
        {"chance": 3, "odds": 3, "probability": 3, "draft": 3, "why": 0.5, "good": 0.5},
        ("team", "opp"),
    ),
    Intent(
        "team_score",
        {"score": 3, "rating": 3, "rated": 3, "percentile": 3, "scorecard": 3, "overall": 1},
        ("team",),
        ("area",),
        phrases={"how good": 2, "how strong": 2, "how bad": 2},
    ),
    Intent(
        "explain_formula",
        {"explain": 3, "compute": 3, "calculate": 3, "formula": 3, "definition": 3, "define": 3},
        ("metric",),
    ),
    Intent(
        "help",
        {"help": 5, "examples": 4, "commands": 4},
        phrases={
            "what can i ask": 6,
            "what can you do": 6,
            "what can i say": 6,
            "how do i use": 5,
            "what questions": 5,
            "can you answer": 5,
            "what do you know": 5,
            "what can you tell me": 5,
            "what do you cover": 5,
        },
    ),
)
INTENT_BY_NAME: dict[str, Intent] = {i.name: i for i in INTENTS}

# Words that only count toward explain_formula when the question names a metric.
_EXPLAIN_SOFT = {"mean": 2.0, "work": 2.0, "works": 2.0, "derived": 2.0}
_TEAM_INTENTS = frozenset(
    i.name for i in INTENTS if "team" in i.required and i.name != "draft_chance"
)
_CHAMPION_INTENTS = frozenset({"counters", "lane_matchup", "champion_stats"})
_OBJECTIVE_INTENTS = frozenset({"first_objective", "objective_timing"})

# One example question per intent; `{team}`-style holes are filled for suggestions.
EXAMPLES: dict[str, str] = {
    "team_record": "What is {team}'s record?",
    "side_record": "How does {team} do on {side} side?",
    "head_to_head": "{team} vs {opp} history",
    "first_objective": "How often does {team} take first {objective}?",
    "objective_timing": "When does {team} take {objective}?",
    "dragon_elements": "Which dragons does {team} fight for?",
    "after_fight": "What does {team} do after winning a fight?",
    "swing": "What happens if we lose first dragon?",
    "counters": "Who counters {champion} {role}?",
    "lane_matchup": "{champion} vs {champion2} {role}",
    "champion_stats": "How is {champion} doing?",
    "who_they_play": "What does {team}'s {role} play?",
    "team_comfort": "{team} signature picks",
    "draft_chance": "What's our draft chance?",
    "team_score": "How good is {team}'s early game?",
    "explain_formula": "How is the {metric} computed?",
    "help": "What can I ask?",
}
# Plain names for intents, used in notes the coach reads.
INTENT_LABELS: dict[str, str] = {
    "team_record": "a team record",
    "side_record": "a side record",
    "head_to_head": "a head-to-head",
    "first_objective": "a first-objective rate",
    "objective_timing": "an objective timing",
    "dragon_elements": "dragon priorities",
    "after_fight": "fight follow-ups",
    "swing": "a swing",
    "counters": "counter picks",
    "lane_matchup": "a lane matchup",
    "champion_stats": "champion stats",
    "who_they_play": "a champion pool",
    "team_comfort": "signature picks",
    "draft_chance": "the draft chance",
    "team_score": "a team score",
    "explain_formula": "a formula",
    "help": "help",
}
HELP_SUGGESTIONS: tuple[str, ...] = (
    "What is their record?",
    "How often do they take first dragon?",
    "Who counters Rumble top?",
    "What's our draft chance?",
    "What can I ask?",
)
_SWING_EXAMPLES: tuple[str, ...] = (
    "What happens if we lose first dragon?",
    "What happens if we fall 1000 gold behind?",
    "What happens if our top laner dies before 10 minutes?",
)
_METRIC_WORDS = {
    "draft_chance": "draft chance",
    "team_start": "team start",
    "usage_score": "usage score",
    "lane_estimate": "lane estimate",
    "wilson": "Wilson interval",
    "win_after": "win after",
    "option_value": "option value",
}


@dataclass
class Found:
    """Entities found in one question, in text order."""

    tokens: list[str]
    rest: list[str] = field(default_factory=list)  # tokens not consumed by a name or metric
    teams: list[tuple[str, tuple[str, ...]]] = field(default_factory=list)  # (ref, ids)
    champions: list[str] = field(default_factory=list)
    metrics: list[str] = field(default_factory=list)
    roles: list[str] = field(default_factory=list)
    sides: list[str] = field(default_factory=list)
    objectives: list[str] = field(default_factory=list)
    areas: list[str] = field(default_factory=list)
    patches: list[str] = field(default_factory=list)
    bad_patches: list[str] = field(default_factory=list)
    trigger: str | None = None
    hypothetical: bool = False  # "if" / "what if" / "suppose": a swing question, not a rate
    swing_unknown: str | None = None  # a swing the question describes that ctx.triggers lacks
    soft_areas: list[str] = field(default_factory=list)  # "fight": an area only beside "score"
    against_first: bool = False  # the first team named follows "vs" / "against" ("record vs T1")
    notes: list[str] = field(default_factory=list)


def _match_phrase(table: dict[tuple[str, ...], Any], toks: list[str], i: int, n: int) -> Any:
    return table.get(tuple(toks[i : i + n])) if i + n <= len(toks) else None


_METRIC_TABLE = {tuple(k.split()): v for k, v in METRIC_PHRASES.items()}
_AREA_TABLE = {tuple(k.split()): v for k, v in AREA_PHRASES.items()}
# Ordinary question words: never fuzzy-matched to a name.
_STOPWORDS = frozenset(
    {
        *("what", "which", "when", "where", "who", "why", "how", "does", "do", "did", "is"),
        *("are", "was", "were", "the", "a", "an", "of", "on", "in", "to", "for", "and", "or"),
        *("with", "at", "by", "from", "team", "teams", "lane", "gold", "lose", "kill", "die"),
        *("death", "minutes", "before", "early", "patch", "take", "get", "have", "has", "their"),
        *("good", "about", "tell", "show", "give", "game", "games", "side", "there", "these"),
        *("those", "would", "could", "should", "think", "after", "about", "other", "every"),
    }
)
_KNOWN_WORDS = (
    frozenset(w for i in INTENTS for w in i.words)
    | frozenset(w for i in INTENTS for p in i.phrases for w in p.split())
    | OUR_WORDS
    | THEIR_WORDS
    | frozenset(_EXPLAIN_SOFT)
    | _STOPWORDS
)


KEYWORD_TYPO_MIN_LEN = 5  # shorter words are never read as a keyword typo
# Every question keyword of 5+ letters that a typo may be corrected to.
_TYPO_VOCAB = frozenset(
    w
    for w in (
        *(w for i in INTENTS for w in i.words),
        *(w for i in INTENTS for p in i.phrases for w in p.split()),
        *(w for k in _AREA_TABLE for w in k),
        *OBJECTIVES,
        *ROLES,
        *_EXPLAIN_SOFT,
        "first",
        "minutes",
        "behind",
    )
    if len(w) >= KEYWORD_TYPO_MIN_LEN
)
# Real words one letter away from a keyword (insert / delete / swap): never "corrected".
_NOT_TYPOS = frozenset({"yearly", "years", "later", "plan", "fights", "fighter", "scored"})


def _allowed_champion(name: str, question: str, has_role: bool) -> bool:
    """Champion names that are English words need a capital letter or a role nearby."""
    key = "".join(tokens(name))
    if key not in COMMON_WORD_CHAMPIONS:
        return True
    return (
        has_role or re.search(r"\b" + re.escape(name[:1].upper() + name[1:]), question) is not None
    )


def _scan(lex: Lexicon, question: str) -> Found:
    toks = tokens(question)
    found = Found(tokens=toks)
    has_role = any(t in ROLES for t in toks)
    i = 0
    while i < len(toks):
        step = _scan_names(lex, question, toks, i, found, has_role)
        if step:
            i += step
            continue
        tok = toks[i]
        _scan_word(lex, tok, found)
        i += 1
    found.hypothetical = bool(set(toks) & _HYPOTHETICAL)
    trigger = _trigger(toks, found)
    if trigger in lex.triggers:
        found.trigger = trigger
    else:
        found.swing_unknown = trigger
    found.areas += [a for k, a in _AREA_TABLE.items() if len(k) > 1 and _has_seq(toks, k)]
    return found


def _has_seq(toks: list[str], seq: tuple[str, ...]) -> bool:
    n = len(seq)
    return any(tuple(toks[i : i + n]) == seq for i in range(len(toks) - n + 1))


def _scan_names(
    lex: Lexicon, question: str, toks: list[str], i: int, found: Found, has_role: bool
) -> int:
    """Consume the longest team, champion or metric name at `i`; return its length (0 if none)."""
    for n in range(min(lex.max_len, len(toks) - i), 0, -1):
        metric = _match_phrase(_METRIC_TABLE, toks, i, n)
        if metric and not (n == 1 and toks[i] == "usage" and "score" not in toks):
            found.metrics.append(metric)
            return n
        ids = _match_phrase(lex.teams, toks, i, n)
        champ = _match_phrase(lex.champions, toks, i, n)
        if champ and _allowed_champion(champ, question, has_role):
            found.champions.append(champ)
            return n
        if ids:
            if not found.teams and i > 0 and toks[i - 1] in ("vs", "against"):
                found.against_first = True
            found.teams.append(("explicit", ids))
            return n
    return 0


def _scan_word(lex: Lexicon, tok: str, found: Found) -> None:
    if tok not in _KNOWN_WORDS and not tok.isdigit() and tok not in lex.fuzzy_pool:
        hit = lex.fuzzy(tok)
        if hit:
            _add_fuzzy(lex, tok, hit, found)
            return
        fixed = _fix_keyword(tok)
        if fixed:
            found.notes.append(f"Reading '{tok}' as {fixed}")
            tok = fixed
    found.rest.append(tok)
    if tok == "fight":
        found.soft_areas.append("teamfights")
    if tok in OUR_WORDS:
        found.teams.append(("our", ()))
    elif tok in THEIR_WORDS:
        found.teams.append(("their", ()))
    elif tok in ROLES:
        found.roles.append(tok)
    elif tok in SIDES:
        found.sides.append(tok)
    elif tok in OBJECTIVES:
        found.objectives.append(tok)
    elif _PATCH.match(tok):
        if not lex.patches or tok in lex.patches:
            found.patches.append(tok)
        else:
            found.bad_patches.append(tok)
    if (tok,) in _AREA_TABLE:
        found.areas.append(_AREA_TABLE[(tok,)])


def _fix_keyword(tok: str) -> str | None:
    """The one question keyword a 5+ letter typo is meant as, else None.

    Only a swap of neighbours or one missing / extra letter counts ("recrod" -> "record",
    "coutner" -> "counter", "frist" -> "first"). A changed letter does not: it turns real words
    into keywords ("going" -> "doing", "change" -> "chance", "store" -> "score").
    """
    if len(tok) < KEYWORD_TYPO_MIN_LEN or tok in _NOT_TYPOS or tok in _TYPO_VOCAB:
        return None
    if (tok,) in _AREA_TABLE:
        return None
    near = [k for k in _TYPO_VOCAB if abs(len(k) - len(tok)) <= 1 and _swap_or_gap(tok, k)]
    return near[0] if len(near) == 1 else None


def _swap_or_gap(a: str, b: str) -> bool:
    if len(a) == len(b):
        diff = [i for i in range(len(a)) if a[i] != b[i]]
        if len(diff) != 2 or diff[1] != diff[0] + 1:
            return False  # one changed letter is not a typo here; see `_fix_keyword`
        return a[diff[0]] == b[diff[1]] and a[diff[1]] == b[diff[0]]
    short, long_ = (a, b) if len(a) < len(b) else (b, a)
    return any(long_[:i] + long_[i + 1 :] == short for i in range(len(long_)))


def _add_fuzzy(lex: Lexicon, tok: str, hit: tuple[str, str], found: Found) -> None:
    kind, key = hit
    if kind == "champion":
        name = lex.champions[tuple(key.split())]
        found.champions.append(name)
    else:
        ids = lex.teams[tuple(key.split())]
        found.teams.append(("explicit", ids))
        name = lex.team_names[ids[0]]
    found.notes.append(f"Reading '{tok}' as {name}")


_HYPOTHETICAL = frozenset({"if", "suppose", "assuming", "imagine"})
_TIMING_WORDS = frozenset({"when", "time", "timing", "clock", "minutes", "fast", "quickly"})
_RATE_WORDS = frozenset({"often", "rate", "percentage", "percent"})


def _subject_is_theirs(found: Found) -> bool:
    """True when the first pronoun is "they" / "them" (the swing happens to the opponent)."""
    return next((ref for ref, _ in found.teams if ref in ("our", "their")), "our") == "their"


def _trigger(toks: list[str], found: Found) -> str | None:
    """The swing trigger a question describes, named the way `ctx.triggers` names it, else None.

    The caller checks the name against the triggers the data has: "we take first dragon" names
    `first_dragon_taken`, which is a swing to describe even when no table holds it.
    """
    words = set(toks)
    if "gold" in words:
        if words & {"behind", "down", "lose", "trail"}:
            return "gold_deficit_crossed_1000"
        if words & {"lead", "up"}:
            return "gold_lead_crossed_1000"
    if "dragon" in found.objectives and "first" in words:
        theirs = _subject_is_theirs(found)
        if words & {"lose", "concede", "miss"}:
            return "first_dragon_taken" if theirs else "first_dragon_lost"
        if found.hypothetical and words & {"take", "get", "secure", "win", "have", "grab"}:
            return "first_dragon_lost" if theirs else "first_dragon_taken"
    event = words & {"kill", "die", "death", "dead", "first"}
    if not event or not words & {"early", "before", "10", "blood", "minutes", "if", "when"}:
        return None
    lane = next((r for r in found.roles if r in ("top", "mid", "bot", "support")), None)
    if lane is None or (event == {"first"} and "blood" not in words):
        return None
    lane = "bot" if lane == "support" else lane
    theirs = _subject_is_theirs(found)
    killed = bool(words & {"kill"}) and not words & {"die", "death", "dead"}
    return f"{'kill' if killed != theirs else 'death'}_{lane}_before_10"


def _phrase_hits(rest: list[str], phrases: dict[str, float]) -> float:
    text = " " + " ".join(rest) + " "
    return sum(w for p, w in phrases.items() if f" {p} " in text)


def _score(intent: Intent, f: Found) -> float:
    rest = set(f.rest)
    score = sum(w for word, w in intent.words.items() if word in rest)
    score += _phrase_hits(f.rest, intent.phrases)
    base = score
    has_team = bool(f.teams)
    name = intent.name
    if name in _TEAM_INTENTS or name == "draft_chance":
        score += 1 if has_team else 0
        score -= 3 if f.champions else 0
        score -= 2 if f.trigger else 0
    if name in ("team_record", "side_record", "head_to_head"):
        score -= 2 if f.objectives else 0
    if name == "team_record":
        score -= 2 if f.sides or "side" in rest else 0
    if name == "side_record":
        score = score + 3 if f.sides else (score + 2.5 if "side" in rest else 0)
    if name == "head_to_head":
        refs = {(r, ids) for r, ids in f.teams}
        named = sum(r == "explicit" for r, _ in refs) >= 2
        if len(refs) >= 2 and (named or _anchored(intent, f)):
            score += 3  # two teams, or a team and a pronoun with "vs" / "against" / "history"
        elif f.against_first:
            score += 2
    if name in _OBJECTIVE_INTENTS:
        score += 2 if f.objectives else -1.5
    if name == "dragon_elements" and "dragon" in f.objectives:
        score += 1
    if name in _CHAMPION_INTENTS:
        score += _champion_fit(name, f)
    if "role" in intent.required or "role" in intent.optional:
        score += 1 if f.roles else (-1.5 if "role" in intent.required else 0)
    if name == "swing":
        score += 5 if f.trigger else (3.5 if f.swing_unknown else 0)
    if name in _OBJECTIVE_INTENTS and f.hypothetical and (f.trigger or f.swing_unknown):
        score -= 2  # "what if they take first dragon" asks what follows, not how often
    if name == "first_objective" and rest & _TIMING_WORDS and not rest & _RATE_WORDS:
        score -= 3  # "what minute do they take first herald" asks when
    if name == "first_objective" and "how early" in " ".join(f.rest) and not rest & _RATE_WORDS:
        score -= 3
    if name == "draft_chance":
        score += 4 if "draft_chance" in f.metrics else 0
        score += 1 if any(r == "our" for r, _ in f.teams) else 0
        score -= 3 if _explain_words(f) else 0
    if name == "team_score":
        score += 2 if _areas(f, _anchored(intent, f)) else 0
    if name == "explain_formula":
        score = _explain_score(score, f)
    if name == "help" and (f.champions or f.metrics or any(r == "explicit" for r, _ in f.teams)):
        score -= 4  # "what do you know about T1" is about T1
    if name == "counters" and not _anchored(intent, f):
        score = min(score, 0.0)
    if name in ("first_objective", "objective_timing", "after_fight") and f.metrics:
        score -= 3
    if name in _BARE_INTENTS and not _has_entities(f) and _anchored(intent, f):
        score = max(score, base)  # a bare "counters" / "matchup" still asks for the champion
    return score


_BARE_INTENTS = frozenset({"counters", "lane_matchup"})


def _has_entities(f: Found) -> bool:
    return bool(
        f.teams
        or f.champions
        or f.metrics
        or f.roles
        or f.sides
        or f.objectives
        or f.patches
        or f.trigger
        or f.swing_unknown
    )


def _areas(f: Found, anchored: bool) -> list[str]:
    """Team-score areas: "draft" only beside "score"; "fight" only in an anchored question."""
    hard = [a for a in f.areas if a != "draft" or "score" in f.rest]
    return hard + (f.soft_areas if anchored else [])


def _anchored(intent: Intent, f: Found) -> bool:
    """True when the question holds one of the intent's strong words (weight 2+) or phrases."""
    rest = set(f.rest)
    return any(w >= 2 and word in rest for word, w in intent.words.items()) or bool(
        _phrase_hits(f.rest, intent.phrases)
    )


def _champion_fit(name: str, f: Found) -> float:
    n = len(f.champions)
    if name == "lane_matchup":
        if n >= 2:
            return 4.0
        return 1.0 if n == 1 and "matchup" in f.rest else -3.0  # asks for the second champion
    if n == 0:
        return -1.5
    return 2.0 - (2.0 if n >= 2 else 0.0)


def _explain_words(f: Found) -> bool:
    return any(w in f.rest for w in INTENT_BY_NAME["explain_formula"].words)


def _explain_score(score: float, f: Found) -> float:
    if not f.metrics:
        return score  # a hard explain word alone still asks which formula
    rest = f.rest
    soft = sum(w for word, w in _EXPLAIN_SOFT.items() if word in rest)
    owned = any(r in ("our", "their") for r, _ in f.teams)
    text = " ".join(rest)
    if not owned and re.search(r"\bwhat is\b|\bwhat does\b|\bwhat are\b", text):
        soft += 2
    if score + soft == 0:
        return 0.0
    return score + soft + 3


def _scores(f: Found) -> list[tuple[str, float]]:
    return sorted(((i.name, _score(i, f)) for i in INTENTS), key=lambda kv: -kv[1])


# ---------------------------------------------------------------- slot filling


def _context_team(lex: Lexicon, context: dict[str, Any], key: str) -> str | None:
    team_id = context.get(key)
    return team_id if team_id in lex.team_names else None


def _resolve_refs(
    lex: Lexicon, f: Found, context: dict[str, Any]
) -> tuple[list[str | tuple[str, ...] | None], list[str]]:
    """Team refs as ids in text order (a tuple = ambiguous short form; None = unfillable)."""
    out: list[str | tuple[str, ...] | None] = []
    for ref, ids in f.teams:
        if ref == "explicit":
            out.append(ids[0] if len(ids) == 1 else ids)
        else:
            out.append(_context_team(lex, context, f"{ref}_team"))
    deduped: list[str | tuple[str, ...] | None] = []
    for team in out:
        if team is None or team not in deduped:
            deduped.append(team)
    return deduped, []


def _fill_teams(
    lex: Lexicon, intent: str, f: Found, context: dict[str, Any], slots: dict[str, str]
) -> tuple[list[str], list[tuple[str, ...]], list[str]]:
    """Fill team / opp. Returns (missing slot names, ambiguous id sets, notes)."""
    spec = INTENT_BY_NAME[intent]
    wanted = [s for s in ("team", "opp") if s in spec.required]
    if not wanted:
        return [], [], []
    refs, notes = _resolve_refs(lex, f, context)
    if intent == "head_to_head" and len(refs) == 1 and f.against_first:
        refs = [_context_team(lex, context, "our_team"), *refs]
        if refs[0]:
            notes.append(f"Using {lex.team_names[refs[0]]} from the setup")
    if "opp" in wanted and len(refs) == 1:
        first = refs[0]
        if intent == "draft_chance":
            refs = [
                _context_team(lex, context, "our_team"),
                _context_team(lex, context, "their_team"),
            ]
        else:
            their = _context_team(lex, context, "their_team")
            our = _context_team(lex, context, "our_team")
            refs = [first, their if first != their else our]
            if refs[1]:
                notes.append(f"Using {lex.team_names[refs[1]]} from the setup")
    if not refs:
        if intent == "draft_chance":
            refs = [
                _context_team(lex, context, "our_team"),
                _context_team(lex, context, "their_team"),
            ]
        else:
            their = _context_team(lex, context, "their_team")
            refs = [their]
            if their:
                notes.append(f"Using {lex.team_names[their]} from the setup")
    missing: list[str] = []
    ambiguous: list[tuple[str, ...]] = []
    for slot, team in zip(wanted, [*refs, None, None], strict=False):
        if isinstance(team, tuple):
            ambiguous.append(team)
            missing.append(slot)
        elif team is None:
            missing.append(slot)
        else:
            slots[slot] = lex.team_names[team]
            slots[f"{slot}_id"] = team
    return missing, ambiguous, notes


def _pick_role(context: dict[str, Any], champion: str) -> str | None:
    for side in ("theirs", "ours"):
        for pick in context.get(side) or []:
            if isinstance(pick, dict) and pick.get("champion") == champion and pick.get("role"):
                return str(pick["role"])
    return None


def _fill_other(
    intent: str, f: Found, context: dict[str, Any], slots: dict[str, str]
) -> tuple[list[str], list[str]]:
    """Fill every non-team slot. Returns (missing slot names, notes)."""
    spec = INTENT_BY_NAME[intent]
    wanted = spec.required + spec.optional
    notes: list[str] = []
    values: dict[str, str | None] = {
        "side": f.sides[0] if f.sides else None,
        "patch": f.patches[0] if f.patches else None,
        "objective": f.objectives[0] if f.objectives else None,
        "champion": f.champions[0] if f.champions else None,
        "champion2": f.champions[1] if len(f.champions) > 1 else None,
        "role": f.roles[0] if f.roles else None,
        "trigger": f.trigger,
        "area": next(iter(_areas(f, True)), None),
        "metric": f.metrics[0] if f.metrics else None,
    }
    if values["role"] is None and values["champion"] and "role" in wanted:
        role = _pick_role(context, values["champion"])
        if role:
            values["role"] = role
            notes.append(f"Using {values['champion']} {role} from the draft")
    if values["patch"] is None and "patch" in wanted and context.get("patch"):
        values["patch"] = str(context["patch"])
        notes.append(f"Using patch {values['patch']} from the setup")
    if values["side"] is None and "side" in spec.required and context.get("side"):
        values["side"] = str(context["side"])
        notes.append(f"Using {values['side']} side from the setup")
    missing = []
    for slot in wanted:
        if slot in ("team", "opp"):
            continue
        value = values.get(slot)
        if value:
            slots[slot] = value
        elif slot in spec.required:
            missing.append(slot)
    return missing, notes


# ---------------------------------------------------------------- suggestions


def _team_candidates(lex: Lexicon, context: dict[str, Any]) -> list[str]:
    ids = [context.get("our_team"), context.get("their_team"), *lex.busiest]
    out: list[str] = []
    for team_id in ids:
        if team_id in lex.team_names and lex.team_names[team_id] not in out:
            out.append(lex.team_names[team_id])
    return out[:5]


def _fill_example(intent: str, slots: dict[str, str], **holes: str) -> str | None:
    values = {"side": "red", "objective": "dragon", "role": "top", "metric": "draft chance"}
    values.update({k: v for k, v in slots.items() if not k.endswith("_id")})
    if "metric" in slots:
        values["metric"] = _METRIC_WORDS.get(slots["metric"], slots["metric"])
    values.update(holes)
    try:
        return EXAMPLES[intent].format(**values)
    except KeyError:
        return None


def _suggest(
    lex: Lexicon,
    intent: str,
    missing: list[str],
    slots: dict[str, str],
    context: dict[str, Any],
    ambiguous: list[tuple[str, ...]],
) -> list[str]:
    """Full example questions that would answer a `clarify`."""
    out: list[str] = []
    hint = lex.champion_roles.get(slots.get("champion", ""))
    if hint and "role" not in slots and "role" not in missing[:1]:
        slots = {**slots, "role": hint}  # the champion's most-played role, never a blind "top"
    if ambiguous:
        names = [lex.team_names[t] for ids in ambiguous for t in ids]
        out += [s for n in names if (s := _fill_example(intent, slots, team=n, opp=n))]
    elif missing and missing[0] in ("team", "opp"):
        teams = _team_candidates(lex, context)
        if missing[0] == "team" and "opp" in missing and len(teams) >= 2:
            out.append(_fill_example(intent, slots, team=teams[0], opp=teams[1]) or "")
        out += [s for t in teams[:3] if (s := _fill_example(intent, slots, **{missing[0]: t}))]
    elif missing and missing[0] == "role":
        roles = sorted(ROLES, key=lambda r: r != hint)  # most-played role first
        out += [s for r in roles if (s := _fill_example(intent, slots, role=r))]
    elif missing and missing[0] == "objective":
        out += [
            s
            for o in ("dragon", "baron", "herald")
            if (s := _fill_example(intent, slots, objective=o))
        ]
    elif missing and missing[0] == "trigger":
        out += list(_SWING_EXAMPLES)
    elif missing and missing[0] == "metric":
        out += [
            s
            for m in ("draft chance", "usage score", "Wilson interval")
            if (s := _fill_example(intent, slots, metric=m))
        ]
    elif missing and missing[0] in ("champion", "champion2"):
        hole = missing[0]
        picks = [
            p.get("champion")
            for k in ("theirs", "ours")
            for p in context.get(k) or []
            if isinstance(p, dict)
        ]
        named = slots.get("champion")
        champs = [c for c in [*picks, "Rumble", "Gnar", "Azir"] if c and c != named][:3]
        for c in champs:
            holes = {hole: c}
            if hole == "champion" and "champion2" in missing:  # a bare "matchup"
                holes["champion2"] = next(o for o in [*champs, "Gnar"] if o != c)
            if hole == "champion" and "role" not in slots and c in lex.champion_roles:
                holes["role"] = lex.champion_roles[c]
            out += [s for s in [_fill_example(intent, slots, **holes)] if s]
    else:
        out += [s for s in [_fill_example(intent, slots)] if s]
    seen: list[str] = []
    for s in out:
        if s and s not in seen and "{" not in s:
            seen.append(s)
    return seen[:5] or list(HELP_SUGGESTIONS)


# ---------------------------------------------------------------- entry points


def _result(
    status: str, intent: str | None, slots: dict[str, str], notes: list[str], sugg: list[str]
) -> dict[str, Any]:
    return {
        "status": status,
        "intent": intent,
        "slots": slots,
        "note": "; ".join(notes) or None,
        "suggestions": sugg,
    }


def _build(
    lex: Lexicon, question: str, context: dict[str, Any] | None
) -> tuple[dict[str, Any], Found, list[tuple[str, float]]]:
    context = context or {}
    f = _scan(lex, question)
    ranked = _scores(f)
    best, top = ranked[0]
    if top < MIN_SCORE:
        return _result("unknown", None, {}, [], list(HELP_SUGGESTIONS)), f, ranked
    slots: dict[str, str] = {}
    notes = list(f.notes)
    notes += [f"Patch {p} is not in the data; using all data" for p in f.bad_patches]
    if f.swing_unknown and best == "swing":
        notes.append("The Swings tables have no row for that moment")
    missing, ambiguous, team_notes = _fill_teams(lex, best, f, context, slots)
    other_missing, other_notes = _fill_other(best, f, context, slots)
    missing += other_missing
    notes += team_notes + other_notes
    second, runner = ranked[1]
    if top - runner < MARGIN:
        teams = [*_team_candidates(lex, context), "T1", "Fnatic"]
        fill = {"team": teams[0], "opp": teams[1], "champion": "Rumble", "champion2": "Gnar"}
        holes = {k: v for k, v in fill.items() if k not in slots}
        if "role" not in slots and slots.get("champion") in lex.champion_roles:
            holes["role"] = lex.champion_roles[slots["champion"]]
        sugg = [s for s in (_fill_example(i, slots, **holes) for i in (best, second)) if s]
        notes.append(f"Did you mean {INTENT_LABELS[best]} or {INTENT_LABELS[second]}?")
        return _result("clarify", best, slots, notes, sugg or list(HELP_SUGGESTIONS)), f, ranked
    if missing:
        sugg = _suggest(lex, best, missing, slots, context, ambiguous)
        return _result("clarify", best, slots, notes, sugg), f, ranked
    return _result("answered", best, slots, notes, []), f, ranked


def parse(lex: Lexicon, question: str, context: dict[str, Any] | None = None) -> dict[str, Any]:
    """Parse one question against `lex` and the on-screen `context` (team ids, side, patch,
    picks). Returns status (answered / clarify / unknown), intent, slots, note and suggestions."""
    return _build(lex, question, context)[0]


def explain(lex: Lexicon, question: str, context: dict[str, Any] | None = None) -> dict[str, Any]:
    """`parse` plus the debug view: tokens, unconsumed tokens, entities and every intent's score."""
    result, f, ranked = _build(lex, question, context)
    return {
        **result,
        "tokens": f.tokens,
        "rest": f.rest,
        "entities": {
            "teams": [(r, list(ids)) for r, ids in f.teams],
            "champions": f.champions,
            "metrics": f.metrics,
            "roles": f.roles,
            "sides": f.sides,
            "objectives": f.objectives,
            "areas": f.areas,
            "patches": f.patches,
            "trigger": f.trigger,
        },
        "scores": [(name, round(score, 2)) for name, score in ranked],
    }
