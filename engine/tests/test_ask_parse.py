"""Ask parser tests (PQ Q2): normalizer, lexicon and intent / slot parsing.

Most tests use a synthetic lexicon built from public team and champion names with made-up ids, so
they need no `var/`. One test repeats the corpus check on the real lexicon and skips when `var/`
is missing. Only the corpus `dev` split is ever read here: the held-out split is run once by the
lead in phase Q6 and must never be looked at, tuned on or printed by these tests.
"""

import json
import os
import statistics
import time
from pathlib import Path

import pytest

from stratejaiz.advise.ask import parse as parse_mod
from stratejaiz.advise.ask.lexicon import Lexicon, lexicon_for
from stratejaiz.advise.ask.normalize import normalize, tokens
from stratejaiz.advise.ask.parse import SLOT_NAMES, explain, parse
from stratejaiz.config import load_config

CORPUS = Path(__file__).parent / "fixtures" / "ask_questions.json"

TEAMS = {
    f"t{i:02d}": name
    for i, name in enumerate(
        [
            "Cloud9 Kia",
            "Fnatic",
            "T1",
            "Gen.G Esports",
            "G2 Esports",
            "Hanwha Life Esports",
            "Karmine Corp",
            "Karmine Corp Blue",
            "Movistar KOI",
            "Team Liquid Alienware",
            "Team Vitality",
            "Team Heretics",
            "GIANTX",
            "SK Gaming",
            "KT Rolster",
            "Dplus KIA",
            "LEVIATÁN",
            "100 Thieves",
            "FlyQuest",
            "NONGSHIM RED FORCE",
        ]
    )
}
CHAMPIONS = [
    "Aatrox",
    "Ahri",
    "Azir",
    "Brand",
    "Ezreal",
    "Gnar",
    "Jinx",
    "K'Sante",
    "Kai'Sa",
    "Kalista",
    "Lee Sin",
    "Mordekaiser",
    "Orianna",
    "Rell",
    "Rumble",
    "Syndra",
    "Taliyah",
    "Varus",
    "Vi",
    "Xin Zhao",
]
PATCHES = ["16.1", "16.2", "16.3", "16.4"]
# Made-up "most-played role" map for the synthetic lexicon (the real one comes from gold).
MAIN_ROLES = {"Azir": "mid", "Kalista": "bot", "Rumble": "top", "Gnar": "top", "Rell": "support"}


@pytest.fixture(scope="module")
def lex():
    return Lexicon.build(
        TEAMS, CHAMPIONS, PATCHES, busiest=["t02", "t03", "t01"], champion_roles=MAIN_ROLES
    )


def _ctx(lex, our="Cloud9 Kia", their="Fnatic", **extra):
    return {"our_team": lex.team_id(our), "their_team": lex.team_id(their), **extra}


def _dev():
    """The corpus dev split only; the held-out split is filtered out before anything reads it."""
    questions = json.loads(CORPUS.read_text())["questions"]
    return [q for q in questions if q["split"] == "dev"]


def _to_ids(lex, context):
    out = dict(context)
    for key in ("our_team", "their_team"):
        if out.get(key):
            out[key] = lex.team_id(out[key])
    return out


def _named(slots):
    return {k: v for k, v in slots.items() if k in SLOT_NAMES}


def _corpus_score(lex):
    dev = _dev()
    intent_ok, slot_ok, misses = 0, 0, []
    for q in dev:
        got = parse(lex, q["question"], _to_ids(lex, q["context"]))
        want = q["expected"]
        same_intent = got["status"] == want["status"] and got["intent"] == want["intent"]
        same_slots = same_intent and _named(got["slots"]) == want["slots"]
        intent_ok += same_intent
        slot_ok += same_slots
        if not same_slots:
            misses.append(q["id"])  # dev ids only
    return intent_ok / len(dev), slot_ok / len(dev), misses


# ---------------------------------------------------------------- corpus


def test_dev_split_meets_intent_and_slot_thresholds(lex):
    intent, slots, misses = _corpus_score(lex)
    assert intent >= 0.95, misses
    assert slots >= 0.90, misses


VAR = load_config(os.environ).var_dir
HAS_VAR = (VAR / "gold" / "teams.parquet").exists() and (
    VAR / "models" / "m4_triggers.parquet"
).exists()


@pytest.mark.skipif(not HAS_VAR, reason="var/ artefacts not built")
def test_dev_split_meets_thresholds_on_the_real_lexicon():
    os.environ.setdefault("OMP_NUM_THREADS", "1")
    from stratejaiz.advise.context import load_context

    ctx = load_context(VAR)
    real = lexicon_for(ctx)
    assert lexicon_for(ctx) is real  # memoised per context
    intent, slots, misses = _corpus_score(real)
    assert intent >= 0.95, misses
    assert slots >= 0.90, misses


# ---------------------------------------------------------------- normalizer


def test_normalize_folds_names_and_keeps_patch_dots():
    assert tokens("K'Sante") == ["ksante"]
    assert tokens("Gen.G") == ["gen", "g"]
    assert tokens("LEVIATÁN") == ["leviatan"]
    assert tokens("T1's record on patch 16.3?") == ["t1", "record", "on", "patch", "16.3"]


def test_normalize_expands_contractions_numbers_and_synonyms():
    assert normalize("What's the jg's win rate") == "what is the jungle winrate"
    assert normalize("1k gold ahead") == "1000 gold lead"
    assert normalize("first drake or nashor, adc / sup") == "first dragon or baron bot support"


# ---------------------------------------------------------------- properties


@pytest.mark.parametrize("variant", [str.upper, str.lower, lambda s: f"  {s}?!  ", str.title])
def test_case_and_punctuation_do_not_change_the_parse(lex, variant):
    for q in _dev():
        context = _to_ids(lex, q["context"])
        plain = parse(lex, q["question"], context)
        changed = parse(lex, variant(q["question"]), context)
        assert (changed["status"], changed["intent"], changed["slots"]) == (
            plain["status"],
            plain["intent"],
            plain["slots"],
        ), q["id"]


# ---------------------------------------------------------------- slots and context


def test_pronouns_fill_from_context_teams(lex):
    ctx = _ctx(lex)
    assert parse(lex, "their record", ctx)["slots"]["team"] == "Fnatic"
    assert parse(lex, "our record", ctx)["slots"]["team"] == "Cloud9 Kia"
    swapped = _ctx(lex, our="T1", their="G2 Esports")
    out = parse(lex, "how have we done against them", swapped)
    assert (out["slots"]["team"], out["slots"]["opp"]) == ("T1", "G2 Esports")


def test_team_slots_carry_names_and_ids(lex):
    out = parse(lex, "T1 vs Gen.G history", _ctx(lex))
    assert out["slots"]["team_id"] == lex.team_id("T1")
    assert out["slots"]["opp_id"] == lex.team_id("Gen.G Esports")


def test_missing_team_defaults_to_their_team_with_a_note(lex):
    out = parse(lex, "how often do teams take first dragon", _ctx(lex))
    assert out["status"] == "answered"
    assert out["slots"]["team"] == "Fnatic"
    assert "Using Fnatic from the setup" in out["note"]


def test_draft_chance_takes_both_teams_from_context(lex):
    out = parse(lex, "what's our draft chance", _ctx(lex, our="T1", their="G2 Esports"))
    assert out["status"] == "answered"
    assert (out["slots"]["team"], out["slots"]["opp"]) == ("T1", "G2 Esports")


def test_one_team_after_against_is_the_opponent_of_our_team(lex):
    out = parse(lex, "record against T1", _ctx(lex))
    assert out["intent"] == "head_to_head"
    assert (out["slots"]["team"], out["slots"]["opp"]) == ("Cloud9 Kia", "T1")


def test_role_comes_from_the_draft_when_the_champion_is_picked(lex):
    picks = [{"role": "top", "champion": "Rumble"}]
    out = parse(lex, "who counters Rumble", _ctx(lex, theirs=picks))
    assert out["status"] == "answered"
    assert out["slots"]["role"] == "top"


def test_context_patch_fills_and_unknown_patch_is_noted(lex):
    out = parse(lex, "Fnatic record", _ctx(lex, patch="16.2"))
    assert out["slots"]["patch"] == "16.2"
    out = parse(lex, "Fnatic record on patch 16.9", _ctx(lex))
    assert "patch" not in out["slots"]
    assert "Patch 16.9 is not in the data" in out["note"]


def test_swing_triggers_use_ctx_trigger_names(lex):
    cases = {
        "what happens if we lose first dragon": "first_dragon_lost",
        "if we fall 1000 gold behind": "gold_deficit_crossed_1000",
        "what do pros do when 1k gold ahead": "gold_lead_crossed_1000",
        "our mid laner dies before 10 minutes": "death_mid_before_10",
        "they kill our bot laner early": "death_bot_before_10",
        "we get a kill top early": "kill_top_before_10",
    }
    for question, trigger in cases.items():
        out = parse(lex, question, _ctx(lex))
        assert (out["intent"], out["slots"].get("trigger")) == ("swing", trigger), question


# ---------------------------------------------------------------- fuzzy and name guards


def test_typos_are_read_and_echoed_in_the_note(lex):
    out = parse(lex, "fnatik record", _ctx(lex))
    assert out["slots"]["team"] == "Fnatic"
    assert "Reading 'fnatik' as Fnatic" in out["note"]
    out = parse(lex, "who counters rumbel top", _ctx(lex))
    assert out["slots"]["champion"] == "Rumble"
    assert "Reading 'rumbel' as Rumble" in out["note"]


def test_short_words_never_fuzzy_match_names(lex):
    found = explain(lex, "does T1 win more on blue", _ctx(lex))
    assert found["entities"]["champions"] == []  # "more" is not "Morde(kaiser)"
    assert Lexicon.build({}, ["Zoe"]).fuzzy("zoes") is None  # 4 letters: too short to guess
    assert Lexicon.build({}, ["Rumble"]).fuzzy("rumbel") == ("champion", "rumble")


def test_common_word_champions_need_a_capital_or_a_role(lex):
    assert parse(lex, "how is Brand doing", _ctx(lex))["slots"].get("champion") == "Brand"
    assert "champion" not in parse(lex, "how is brand doing", _ctx(lex))["slots"]
    assert parse(lex, "who counters vi jungle", _ctx(lex))["slots"]["champion"] == "Vi"


# ---------------------------------------------------------------- clarify and unknown


def test_ambiguous_short_team_name_asks_which_team(lex):
    out = parse(lex, "karmine record", _ctx(lex))
    assert (out["status"], out["intent"]) == ("clarify", "team_record")
    assert any("Karmine Corp Blue" in s for s in out["suggestions"])
    assert any("Karmine Corp's" in s for s in out["suggestions"])


def test_missing_required_slot_asks_with_ready_questions(lex):
    out = parse(lex, "who counters Rumble", _ctx(lex))
    assert (out["status"], out["intent"]) == ("clarify", "counters")
    assert "Who counters Rumble top?" in out["suggestions"]


def test_missing_team_without_context_suggests_busy_teams(lex):
    out = parse(lex, "record", {})
    assert (out["status"], out["intent"]) == ("clarify", "team_record")
    assert out["suggestions"][0] == "What is T1's record?"  # busiest first


def test_close_scores_ask_which_intent(lex, monkeypatch):
    monkeypatch.setattr(parse_mod, "MARGIN", 100.0)
    out = parse(lex, "Fnatic record", _ctx(lex))
    assert out["status"] == "clarify"
    assert len(out["suggestions"]) == 2
    assert out["note"].startswith("Did you mean")


def test_off_topic_questions_are_unknown_with_help_suggestions(lex):
    for question in ("what's the weather tomorrow", "best pizza in town", "asdkjh qwe"):
        out = parse(lex, question, _ctx(lex))
        assert (out["status"], out["intent"], out["slots"]) == ("unknown", None, {})
        assert out["suggestions"]


def test_explain_returns_scores_for_every_intent(lex):
    out = explain(lex, "Fnatic record", _ctx(lex))
    assert out["scores"][0][0] == "team_record"
    assert len(out["scores"]) == len(parse_mod.INTENTS) == 17


# ---------------------------------------------------------------- speed


def test_parse_p95_is_under_20_ms(lex):
    questions = [(q["question"], _to_ids(lex, q["context"])) for q in _dev()]
    times = []
    for _ in range(5):
        for question, context in questions:
            start = time.perf_counter()
            parse(lex, question, context)
            times.append(time.perf_counter() - start)
    p95 = statistics.quantiles(times, n=20)[-1]
    assert p95 < 0.020, f"p95 {p95 * 1000:.2f} ms"


# ---------------------------------------------------------------- gap categories (after Q6 holdout)
# New phrasings written for each gap category the held-out run found; none is a held-out string.


def test_winning_a_fight_reads_as_after_fight_even_beside_a_pronoun(lex):
    for question in (
        "what does G2 do once they win a fight",
        "when they win the teamfight what comes next",
        "T1 after they win a fight",
    ):
        out = parse(lex, question, _ctx(lex))
        assert (out["status"], out["intent"]) == ("answered", "after_fight"), question


def test_area_words_fill_the_team_score_area(lex):
    cases = {
        "G2 objective rating": "objectives",
        "how good is T1's fighting": "teamfights",
        "Fnatic fights score": "teamfights",
        "how strong is their laning": "early",
    }
    for question, area in cases.items():
        out = parse(lex, question, _ctx(lex))
        assert (out["intent"], out["slots"].get("area")) == ("team_score", area), question


def test_fight_alone_is_not_a_team_score_area(lex):
    out = explain(lex, "what do they do after a fight", _ctx(lex))
    assert out["intent"] == "after_fight"
    assert dict(out["scores"])["team_score"] <= 1  # no area bonus without "score" / "how good"


def test_team_and_pronoun_without_vs_is_not_a_head_to_head(lex):
    out = explain(lex, "T1 record when they play", _ctx(lex))
    assert (out["status"], out["intent"]) == ("answered", "team_record")
    assert dict(out["scores"])["head_to_head"] < 3


def test_formula_phrases_name_their_metric(lex):
    cases = {
        "explain delta win": "option_value",
        "what does Δ win mean": "option_value",
        "how are option points computed": "option_value",
        "what does start chance mean": "team_start",
        "what does usage score mean": "usage_score",
    }
    for question, metric in cases.items():
        out = parse(lex, question, _ctx(lex))
        assert (out["intent"], out["slots"].get("metric")) == ("explain_formula", metric), question


def test_help_phrasings(lex):
    for question in ("which questions can you answer", "what do you know", "what can you do"):
        assert parse(lex, question, _ctx(lex))["intent"] == "help", question
    assert parse(lex, "what do you know about T1", _ctx(lex))["intent"] != "help"


def test_keyword_typos_are_read_and_echoed(lex):
    cases = {
        "G2 recrod": ("team_record", "record"),
        "who coutner Gnar top": ("counters", "counter"),
        "T1 frist baron rate": ("first_objective", "first"),
        "Fnatic singature picks": ("team_comfort", "signature"),
    }
    for question, (intent, word) in cases.items():
        out = parse(lex, question, _ctx(lex))
        assert out["intent"] == intent, question
        assert f"as {word}" in out["note"], question


def test_changed_letters_never_turn_words_into_keywords(lex):
    for question in ("is it going to rain", "what will change tomorrow", "a store near me"):
        assert parse(lex, question, _ctx(lex))["status"] == "unknown", question


def test_side_word_without_a_side_asks_for_the_side_record(lex):
    out = parse(lex, "side record", {})
    assert (out["status"], out["intent"]) == ("clarify", "side_record")
    out = parse(lex, "what is T1's side record", {})
    assert (out["status"], out["intent"], out["slots"]["team"]) == ("clarify", "side_record", "T1")


def test_lane_matchup_with_one_champion_asks_for_the_other(lex):
    out = parse(lex, "lane matchup Gnar", {})
    assert (out["status"], out["intent"]) == ("clarify", "lane_matchup")
    assert out["slots"]["champion"] == "Gnar"
    assert "Gnar vs Rumble top" in out["suggestions"]


# ---------------------------------------------------------------- gap categories, round 2


def test_record_questions_without_the_word_record(lex):
    for question in (
        "how many wins has Fnatic got",
        "G2 wins this split",
        "Movistar KOI results",
        "how many games did T1 win",
    ):
        out = parse(lex, question, _ctx(lex))
        assert (out["status"], out["intent"]) == ("answered", "team_record"), question


def test_timing_words_beat_first_and_rate_words_keep_first(lex):
    timing = (
        "at what minute does G2 take the first dragon",
        "how early do they grab first herald",
        "first baron timing for T1",
        "what time do we get first grubs",
    )
    for question in timing:
        assert parse(lex, question, _ctx(lex))["intent"] == "objective_timing", question
    scores = dict(explain(lex, "when is their first dragon", _ctx(lex))["scores"])
    assert scores["objective_timing"] - scores["first_objective"] >= 3  # a clear win, not a tie
    rate = ("how often does G2 take first baron", "T1 first herald rate", "first dragon percentage")
    for question in rate:
        assert parse(lex, question, _ctx(lex))["intent"] == "first_objective", question


def test_what_if_questions_are_swings_seen_from_our_side(lex):
    cases = {
        "what if they secure first dragon": "first_dragon_lost",
        "suppose the enemy gets first drake": "first_dragon_lost",
        "if we lose the first dragon what then": "first_dragon_lost",
        "what if we end up behind on gold": "gold_deficit_crossed_1000",
    }
    for question, trigger in cases.items():
        out = parse(lex, question, _ctx(lex))
        assert (out["intent"], out["slots"].get("trigger")) == ("swing", trigger), question


def test_a_swing_the_data_lacks_asks_with_swing_examples(lex):
    out = parse(lex, "what if we get first dragon", _ctx(lex))
    assert (out["status"], out["intent"]) == ("clarify", "swing")  # no first_dragon_taken table
    assert "no row" in out["note"]
    assert out["suggestions"][0].startswith("What happens if")


def test_more_counter_phrasings(lex):
    for question in (
        "who is good into Gnar top",
        "what's strong into Azir mid",
        "what should I pick into Rumble top",
        "best answer to Ahri mid",
    ):
        out = parse(lex, question, _ctx(lex))
        assert (out["status"], out["intent"]) == ("answered", "counters"), question


def test_comfort_and_pool_phrasings_split_cleanly(lex):
    comfort = ("what is G2 best at", "T1 strongest champions", "their comfort picks")
    for question in comfort:
        assert parse(lex, question, _ctx(lex))["intent"] == "team_comfort", question
    pool = ("what does G2 usually pick", "champions T1 plays", "their mid champions")
    for question in pool:
        assert parse(lex, question, _ctx(lex))["intent"] == "who_they_play", question


def test_a_bare_intent_word_asks_with_ready_questions(lex):
    for question, intent in (("counters", "counters"), ("matchup?", "lane_matchup")):
        out = parse(lex, question, {})
        assert (out["status"], out["intent"]) == ("clarify", intent), question
        assert out["suggestions"] and "What can I ask?" not in out["suggestions"], question


def test_one_champion_suggestions_use_its_most_played_role(lex):
    out = parse(lex, "lane matchup Azir", {})
    assert out["suggestions"][0] == "Azir vs Rumble mid"
    out = parse(lex, "who counters Kalista", {})
    assert out["suggestions"][0] == "Who counters Kalista bot?"


@pytest.mark.skipif(not HAS_VAR, reason="var/ artefacts not built")
def test_real_lexicon_knows_most_played_roles():
    from stratejaiz.advise.context import load_context

    real = lexicon_for(load_context(VAR))
    assert real.champion_roles
    assert set(real.champion_roles.values()) <= {"top", "jungle", "mid", "bot", "support"}
