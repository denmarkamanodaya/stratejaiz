"""Ask text normalizer (PQ Q2): question text to a list of plain tokens.

Pure and stdlib only. The same function normalizes questions and lexicon names, so a name and a
question that mention it always produce the same tokens. Steps:

1. NFC, straight quotes, case-fold, accents folded to ASCII ("LEVIATÁN" -> "leviatan").
2. Contractions expanded ("what's" -> "what is"), then possessive "'s" dropped ("T1's" -> "t1"),
   then every other apostrophe dropped ("K'Sante" -> "ksante"), so names with and without the
   apostrophe meet.
3. "." kept only between digits (patches such as "16.3"); every other punctuation mark becomes a
   space ("Gen.G" -> "gen g").
4. "1k" -> "1000", multi-word phrases joined ("win rate" -> "winrate"), and single-token
   synonyms mapped ("jg" -> "jungle", "drake" -> "dragon", "nashor" -> "baron", "adc" -> "bot").

The plan is `docs/phases/phase-q-ask-engine.md` (Parser design, step 1).
"""

from __future__ import annotations

import re
import unicodedata

_QUOTES = str.maketrans(
    {chr(0x2018): "'", chr(0x2019): "'", chr(0x201C): '"', chr(0x201D): '"', "`": "'"}
)
_POSSESSIVE = re.compile(r"(?<=\w)'s\b")
_CONTRACTIONS = {
    "what's": "what is",
    "whats": "what is",
    "who's": "who is",
    "how's": "how is",
    "where's": "where is",
    "when's": "when is",
    "it's": "it is",
    "we're": "we are",
    "they're": "they are",
    "don't": "do not",
    "doesn't": "does not",
    "didn't": "did not",
    "isn't": "is not",
    "can't": "cannot",
}
_CONTRACTION_RE = re.compile(r"\b(" + "|".join(re.escape(k) for k in _CONTRACTIONS) + r")\b")
_DOT_KEEP = re.compile(r"(?<=\d)\.(?=\d)")
_PUNCT = re.compile(r"[^\w\s\x00]")
_THOUSANDS = re.compile(r"\b(\d+(?:\.\d+)?)k\b")
_SPACE = re.compile(r"\s+")

# Multi-word phrases joined into one token before synonyms (longest first).
PHRASES: tuple[tuple[str, str], ...] = (
    ("head to head", "h2h"),
    ("win rate", "winrate"),
    ("win rates", "winrate"),
    ("win percentage", "winrate"),
    ("ban rate", "banrate"),
    ("pick rate", "pickrate"),
    ("void grubs", "grubs"),
    ("voidgrubs", "grubs"),
    ("rift herald", "herald"),
    ("team fight", "teamfight"),
    ("team fights", "teamfight"),
    ("bot lane", "bot"),
    ("bottom lane", "bot"),
    ("top lane", "top"),
    ("mid lane", "mid"),
    ("middle lane", "mid"),
    ("follow up", "followup"),
    ("follow ups", "followup"),
    ("fall behind", "behind"),
    ("blue side", "blue"),
    ("match up", "matchup"),
    ("match ups", "matchup"),
    ("red side", "red"),
)

# Single token -> canonical token.
SYNONYMS: dict[str, str] = {
    "jg": "jungle",
    "jgl": "jungle",
    "jungler": "jungle",
    "junglers": "jungle",
    "adc": "bot",
    "ad": "bot",
    "marksman": "bot",
    "bottom": "bot",
    "carry": "bot",
    "sup": "support",
    "supp": "support",
    "supports": "support",
    "middle": "mid",
    "midlane": "mid",
    "toplane": "top",
    "botlane": "bot",
    "drake": "dragon",
    "drakes": "dragon",
    "dragons": "dragon",
    "drag": "dragon",
    "nashor": "baron",
    "barons": "baron",
    "heralds": "herald",
    "grub": "grubs",
    "voidgrub": "grubs",
    "towers": "tower",
    "turret": "tower",
    "turrets": "tower",
    "fights": "fight",
    "teamfights": "teamfight",
    "ahead": "lead",
    "leading": "lead",
    "deficit": "behind",
    "trailing": "behind",
    "versus": "vs",
    "v": "vs",
    "wr": "winrate",
    "winrates": "winrate",
    "counters": "counter",
    "countered": "counter",
    "countering": "counter",
    "counterpick": "counter",
    "counterpicks": "counter",
    "elements": "element",
    "souls": "soul",
    "champs": "champions",
    "chances": "chance",
    "matchups": "matchup",
    "gets": "get",
    "getting": "get",
    "got": "get",
    "takes": "take",
    "taking": "take",
    "took": "take",
    "secures": "secure",
    "securing": "secure",
    "secured": "secure",
    "grabs": "grab",
    "grabbing": "grab",
    "grabbed": "grab",
    "\u03b4": "delta",  # Greek small delta: "Δ win" -> "delta win"
    "played": "play",
    "champ": "champion",
    "mins": "minutes",
    "min": "minutes",
    "minute": "minutes",
    "laners": "laner",
    "picks": "pick",
    "picked": "pick",
    "picking": "pick",
    "bans": "ban",
    "banned": "ban",
    "banning": "ban",
    "kills": "kill",
    "killed": "kill",
    "deaths": "death",
    "dies": "die",
    "died": "die",
    "dying": "die",
    "wins": "win",
    "winning": "win",
    "won": "win",
    "loses": "lose",
    "losing": "lose",
    "lost": "lose",
    "loss": "lose",
    "computed": "compute",
    "computes": "compute",
    "calculated": "calculate",
    "calculates": "calculate",
    "means": "mean",
    "meaning": "mean",
}


def fold(text: str) -> str:
    """NFC, straight quotes, case-fold and accents removed; punctuation is kept."""
    text = unicodedata.normalize("NFC", text).translate(_QUOTES).casefold()
    decomposed = unicodedata.normalize("NFD", text)
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch))


def _join_phrases(tokens: list[str]) -> list[str]:
    out: list[str] = []
    i = 0
    while i < len(tokens):
        for phrase, joined in PHRASES:
            words = phrase.split()
            if tokens[i : i + len(words)] == words:
                out.append(joined)
                i += len(words)
                break
        else:
            out.append(tokens[i])
            i += 1
    return out


def raw_tokens(text: str) -> list[str]:
    """Tokens after folding and punctuation only (no phrases or synonyms); names use this."""
    text = fold(text)
    text = _CONTRACTION_RE.sub(lambda m: _CONTRACTIONS[m.group(1)], text)
    text = _POSSESSIVE.sub("", text)
    text = text.replace("'", "")
    text = _DOT_KEEP.sub("\x00", text)
    text = _PUNCT.sub(" ", text).replace("_", " ")
    text = _THOUSANDS.sub(lambda m: str(int(float(m.group(1)) * 1000)), text)
    return [t.replace("\x00", ".") for t in _SPACE.split(text) if t]


def tokens(text: str) -> list[str]:
    """Question tokens: folded, punctuation stripped, phrases joined and synonyms mapped."""
    return [SYNONYMS.get(t, t) for t in _join_phrases(raw_tokens(text))]


def normalize(text: str) -> str:
    """`tokens(text)` joined by single spaces."""
    return " ".join(tokens(text))
