"""Ask lexicon (PQ Q2): every entity a question can name, built once per context.

Entities are keyed by their normalized token tuple (`normalize.tokens`), so lookup is a
longest-match walk over the question tokens. Teams come from `ctx.team_names` plus short forms
generated from each name and a small hand alias map of public nicknames; champions come from
`ctx.champions` plus their squashed form ("xinzhao", "ksante") and a hand alias map. Roles, sides,
objectives, team-score areas, swing triggers and formula metrics are fixed vocabularies. Patches
are validated against the patches the gold tables know.

`Lexicon.build` takes plain lists so tests need no `var/`; `lexicon_for(ctx)` builds from a loaded
context and memoises the result in `ctx.cache`. Plan: `docs/phases/phase-q-ask-engine.md`.
"""

from __future__ import annotations

import difflib
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from typing import Any

from stratejaiz.advise.ask.normalize import tokens
from stratejaiz.advise.context import cache_key, memo

ROLES: tuple[str, ...] = ("top", "jungle", "mid", "bot", "support")
SIDES: tuple[str, ...] = ("blue", "red")
OBJECTIVES: tuple[str, ...] = ("dragon", "baron", "herald", "grubs", "tower")
AREAS: tuple[str, ...] = ("early", "objectives", "teamfights", "vision", "draft")
TRIGGERS: tuple[str, ...] = (
    "first_dragon_lost",
    "gold_deficit_crossed_1000",
    "gold_lead_crossed_1000",
    "kill_top_before_10",
    "kill_mid_before_10",
    "kill_bot_before_10",
    "death_top_before_10",
    "death_mid_before_10",
    "death_bot_before_10",
)
METRICS: tuple[str, ...] = (
    "draft_chance",
    "team_start",
    "usage_score",
    "lane_estimate",
    "wilson",
    "win_after",
    "option_value",
)

# Token phrase -> metric key. Phrases are matched on normalized tokens.
METRIC_PHRASES: dict[str, str] = {
    "draft chance": "draft_chance",
    "draft score": "draft_chance",
    "win chance": "draft_chance",
    "team start": "team_start",
    "start score": "team_start",
    "usage score": "usage_score",
    "usage": "usage_score",
    "lane estimate": "lane_estimate",
    "lane estimates": "lane_estimate",
    "wilson": "wilson",
    "wilson interval": "wilson",
    "wilson score": "wilson",
    "confidence interval": "wilson",
    "win after": "win_after",
    "option value": "option_value",
    "option values": "option_value",
    "points": "option_value",
    "option points": "option_value",
    "delta win": "option_value",
    "start chance": "team_start",
}

# Token phrase -> team-score area.
AREA_PHRASES: dict[str, str] = {
    "early": "early",
    "early game": "early",
    "laning": "early",
    "laning phase": "early",
    "lane phase": "early",
    "objectives": "objectives",
    "objective": "objectives",
    "objective control": "objectives",
    "teamfight": "teamfights",
    "teamfighting": "teamfights",
    "fighting": "teamfights",
    "vision": "vision",
    "warding": "vision",
    "wards": "vision",
    "draft": "draft",
    "drafting": "draft",
}

# Words dropped when generating team short forms ("Hanwha Life Esports" -> "hanwha life").
GENERIC_TEAM_WORDS: frozenset[str] = frozenset(
    {"esports", "esport", "gaming", "team", "club", "university", "kia", "alienware"}
)
# Words never used alone as a team short form (ordinary English or too generic).
_NO_SOLO: frozenset[str] = frozenset(
    {"red", "blue", "los", "pain", "the", "ok", "force", "corp", "life", "stars", "vivo", "dn"}
)

# Public nicknames -> exact team name. An entry is used only when that name is in the context.
TEAM_ALIASES: dict[str, str] = {
    "geng": "Gen.G Esports",
    "gen g": "Gen.G Esports",
    "gen": "Gen.G Esports",
    "c9": "Cloud9 Kia",
    "c9 kia": "Cloud9 Kia",
    "cloud 9": "Cloud9 Kia",
    "hle": "Hanwha Life Esports",
    "hanwha": "Hanwha Life Esports",
    "kc": "Karmine Corp",
    "kcorp": "Karmine Corp",
    "kcb": "Karmine Corp Blue",
    "koi": "Movistar KOI",
    "mkoi": "Movistar KOI",
    "tl": "Team Liquid Alienware",
    "liquid": "Team Liquid Alienware",
    "team liquid": "Team Liquid Alienware",
    "vit": "Team Vitality",
    "vitality": "Team Vitality",
    "th": "Team Heretics",
    "heretics": "Team Heretics",
    "fnc": "Fnatic",
    "gx": "GIANTX",
    "giants": "GIANTX",
    "sk": "SK Gaming",
    "navi": "Natus Vincere",
    "fly": "FlyQuest",
    "fq": "FlyQuest",
    "dk": "Dplus KIA",
    "dplus": "Dplus KIA",
    "damwon": "Dplus KIA",
    "kt": "KT Rolster",
    "ns": "NONGSHIM RED FORCE",
    "nongshim": "NONGSHIM RED FORCE",
    "bro": "OKSavingsBank BRION",
    "brion": "OKSavingsBank BRION",
    "bfx": "BNK FearX",
    "fearx": "BNK FearX",
    "dnf": "DN FREECS",
    "freecs": "DN FREECS",
    "sr": "Shopify Rebellion",
    "100t": "100 Thieves",
    "thieves": "100 Thieves",
    "dig": "Dignitas",
    "lr": "Los Ratones",
    "ratones": "Los Ratones",
    "lev": "LEVIATÁN",
    "kalunga": "RED Kalunga",
    "vks": "Vivo Keyd Stars",
    "keyd": "Vivo Keyd Stars",
    "zeus": "Zeu5 Esports",
    "pain gaming": "Pain Gaming",
    "g2": "G2 Esports",
    "t1": "T1",
    "skt": "T1",
    "skt t1": "T1",
}

# Common short names -> exact champion name. Used only when that champion is in the context.
CHAMPION_ALIASES: dict[str, str] = {
    "nunu": "Nunu & Willump",
    "mf": "Miss Fortune",
    "tf": "Twisted Fate",
    "j4": "Jarvan IV",
    "jarvan": "Jarvan IV",
    "asol": "Aurelion Sol",
    "aurelion": "Aurelion Sol",
    "kog": "Kog'Maw",
    "khazix": "Kha'Zix",
    "kha": "Kha'Zix",
    "cho": "Cho'Gath",
    "lb": "LeBlanc",
    "mundo": "Dr. Mundo",
    "tahm": "Tahm Kench",
    "renata": "Renata Glasc",
    "xin": "Xin Zhao",
    "lee": "Lee Sin",
    "ww": "Warwick",
    "gp": "Gangplank",
    "kass": "Kassadin",
    "morde": "Mordekaiser",
    "naut": "Nautilus",
    "sej": "Sejuani",
    "voli": "Volibear",
    "ez": "Ezreal",
    "cait": "Caitlyn",
    "kaisa": "Kai'Sa",
    "ori": "Orianna",
    "panth": "Pantheon",
    "trist": "Tristana",
    "tk": "Tahm Kench",
    "yuumi": "Yuumi",
    "heca": "Hecarim",
    "vlad": "Vladimir",
    "fiddle": "Fiddlesticks",
    "rek": "Rek'Sai",
    "reksai": "Rek'Sai",
    "wu": "Wukong",
    "zil": "Zilean",
    "sera": "Seraphine",
    "blitz": "Blitzcrank",
    "malz": "Malzahar",
    "sol": "Aurelion Sol",
}

# Champion names that are also ordinary English words: matched only when the question writes
# them capitalized, or names a role (the "Vi" risk in the plan).
COMMON_WORD_CHAMPIONS: frozenset[str] = frozenset(
    {"brand", "karma", "jinx", "vi", "mel", "bard", "vex", "zac", "rell", "senna", "sion", "nami"}
)

FUZZY_CUTOFF = 0.85  # difflib ratio; the plan's cutoff
FUZZY_MIN_LEN = 5  # shorter tokens never fuzzy-match ("more" is not "Morde")


def phrase(text: str) -> tuple[str, ...]:
    """The lexicon key for a name: its normalized tokens."""
    return tuple(tokens(text))


@dataclass(frozen=True)
class Lexicon:
    """Entity tables keyed by normalized token tuples. Read-only once built."""

    team_names: dict[str, str]  # team id -> display name
    teams: dict[tuple[str, ...], tuple[str, ...]]  # phrase -> team ids (more than one = ambiguous)
    champions: dict[tuple[str, ...], str]  # phrase -> champion name
    patches: frozenset[str]
    triggers: frozenset[str]
    exact_team_keys: frozenset[tuple[str, ...]] = field(default_factory=frozenset)
    max_len: int = 1
    fuzzy_pool: dict[str, tuple[str, str]] = field(default_factory=dict)  # token -> (kind, key)
    busiest: tuple[str, ...] = ()  # team ids, most games first (clarify suggestions)
    champion_roles: dict[str, str] = field(default_factory=dict)  # champion -> most-played role

    @staticmethod
    def build(
        team_names: Mapping[str, str],
        champions: Iterable[str],
        patches: Iterable[str] = (),
        triggers: Iterable[str] = TRIGGERS,
        busiest: Iterable[str] = (),
        champion_roles: Mapping[str, str] | None = None,
    ) -> Lexicon:
        """Build from plain lists: `team_names` maps team id to name; `champions` are names;
        `champion_roles` maps a champion to its most-played role (clarify suggestions)."""
        teams = _team_table(team_names)
        champions = list(champions)
        champs = _champion_table(champions)
        exact = frozenset(phrase(name) for name in team_names.values())
        pool: dict[str, tuple[str, str]] = {}
        for name in set(champions):  # full names only, never the short aliases
            key = phrase(name)
            pool.setdefault("".join(key), ("champion", " ".join(key)))
        for key, ids in teams.items():
            if len(ids) == 1 and (key in exact or len("".join(key)) >= 5):
                pool.setdefault("".join(key), ("team", " ".join(key)))
        longest = max((len(k) for k in [*teams, *champs]), default=1)
        return Lexicon(
            team_names=dict(team_names),
            teams=teams,
            champions=champs,
            patches=frozenset(patches),
            triggers=frozenset(triggers) or frozenset(TRIGGERS),
            exact_team_keys=exact,
            max_len=max(longest, 3),
            fuzzy_pool=pool,
            busiest=tuple(t for t in busiest if t in team_names),
            champion_roles={c: r for c, r in (champion_roles or {}).items() if r in ROLES},
        )

    def team_id(self, name: str) -> str | None:
        """The id of the team with exactly this display name, or None."""
        ids = self.teams.get(phrase(name), ())
        for team_id in ids:
            if self.team_names[team_id] == name:
                return team_id
        return ids[0] if len(ids) == 1 else None

    def fuzzy(self, token: str) -> tuple[str, str] | None:
        """(kind, key) for one unknown token close to a team or champion name, else None.

        A difflib ratio of `FUZZY_CUTOFF` or more matches. One typo in a short name scores below
        that ("fnatik" vs "fnatic" is 0.83), so a single edit (insert, delete, substitute or swap
        two neighbours) also matches for tokens of 5+ letters. Two equally close names: no match.
        """
        if len(token) < FUZZY_MIN_LEN or token.isdigit():
            return None
        close = difflib.get_close_matches(token, list(self.fuzzy_pool), n=2, cutoff=FUZZY_CUTOFF)
        if len(close) == 1 or (
            len(close) == 2 and _ratio(token, close[0]) > _ratio(token, close[1])
        ):
            return self.fuzzy_pool[close[0]]
        if len(token) >= 5:
            near = [
                k for k in self.fuzzy_pool if abs(len(k) - len(token)) <= 1 and _one_edit(token, k)
            ]
            if len(near) == 1:
                return self.fuzzy_pool[near[0]]
        return None


def _ratio(a: str, b: str) -> float:
    return difflib.SequenceMatcher(None, a, b).ratio()


def _one_edit(a: str, b: str) -> bool:
    """True when `a` and `b` differ by exactly one edit (Damerau: a swap of neighbours counts)."""
    if a == b:
        return False
    if len(a) == len(b):
        diff = [i for i in range(len(a)) if a[i] != b[i]]
        if len(diff) == 1:
            return True
        i, j = diff[0], diff[-1]
        return len(diff) == 2 and j == i + 1 and a[i] == b[j] and a[j] == b[i]
    short, long_ = (a, b) if len(a) < len(b) else (b, a)
    return any(long_[:i] + long_[i + 1 :] == short for i in range(len(long_)))


def _team_forms(name: str) -> set[tuple[str, ...]]:
    """Generated short forms of one team name (the full name included)."""
    full = phrase(name)
    forms = {full}
    core = tuple(t for t in full if t not in GENERIC_TEAM_WORDS)
    if core and core != full:
        forms.add(core)
    if core:
        forms.add(("".join(core),))  # "gen g" -> "geng"
        if len(core) >= 2 and core[0] not in _NO_SOLO and len(core[0]) >= 3:
            forms.add(core[:1])  # "hanwha life" -> "hanwha"
        if len(core) >= 3:
            forms.add(core[:2])
    if len(full) >= 3:
        initials = "".join(t[0] for t in full)
        forms.add((initials,))  # "hanwha life esports" -> "hle"
    return {f for f in forms if f and not (len(f) == 1 and f[0] in _NO_SOLO)}


def _team_table(team_names: Mapping[str, str]) -> dict[tuple[str, ...], tuple[str, ...]]:
    table: dict[tuple[str, ...], list[str]] = {}
    exact = {phrase(name): team_id for team_id, name in team_names.items()}
    by_name = {name: team_id for team_id, name in team_names.items()}
    for team_id, name in sorted(team_names.items()):
        for form in _team_forms(name):
            ids = table.setdefault(form, [])
            if team_id not in ids:
                ids.append(team_id)
    for key, team_id in exact.items():  # a full name always wins over a short form
        table[key] = [team_id]
    for alias, name in TEAM_ALIASES.items():
        if name in by_name:
            table[phrase(alias)] = [by_name[name]]
    return {k: tuple(v) for k, v in table.items()}


def _champion_table(champions: Iterable[str]) -> dict[tuple[str, ...], str]:
    names = set(champions)
    table: dict[tuple[str, ...], str] = {}
    for name in sorted(names):
        key = phrase(name)
        table[key] = name
        table[("".join(key),)] = name  # "xin zhao" -> "xinzhao", "dr mundo" -> "drmundo"
    for alias, name in CHAMPION_ALIASES.items():
        if name in names:
            table.setdefault(phrase(alias), name)
    return table


def _known_patches(ctx: Any) -> list[str]:
    gold = getattr(ctx, "gold", None) or {}
    table = gold.get("patch_games")
    if table is None or "patch" not in table.columns:
        return []
    return [p for p in table["patch"].unique().to_list() if p]


def _trigger_names(ctx: Any) -> list[str]:
    triggers = getattr(ctx, "triggers", None)
    if triggers is None or "trigger" not in getattr(triggers, "columns", []):
        return list(TRIGGERS)
    return [t for t in triggers["trigger"].unique().to_list() if t]


def _busiest(ctx: Any) -> list[str]:
    gold = getattr(ctx, "gold", None) or {}
    table = gold.get("teams")
    if table is None or "games" not in table.columns:
        return []
    return table.sort("games", descending=True)["team_id"].head(3).to_list()


def _main_roles(ctx: Any) -> dict[str, str]:
    """Each champion's most-played role from gold `champ_role_baseline` (games `n`)."""
    gold = getattr(ctx, "gold", None) or {}
    table = gold.get("champ_role_baseline")
    if table is None or not {"champion", "role", "n"} <= set(table.columns):
        return {}
    ranked = table.sort(["champion", "n", "role"], descending=[False, True, False])
    return dict(
        ranked.unique(subset="champion", keep="first").select("champion", "role").iter_rows()
    )


def lexicon_for(ctx: Any) -> Lexicon:
    """The lexicon for a loaded context, built once and memoised in `ctx.cache`."""
    return memo(
        ctx,
        cache_key("ask-lexicon"),
        lambda: Lexicon.build(
            getattr(ctx, "team_names", {}) or {},
            getattr(ctx, "champions", set()) or set(),
            _known_patches(ctx),
            _trigger_names(ctx),
            _busiest(ctx),
            _main_roles(ctx),
        ),
    )
