"""Ask templates (PQ, answers phase): every sentence an answer can hold, as fixed text with holes.

Rules (plan `docs/phases/phase-q-ask-engine.md`, tested in `tests/test_ask_answers.py`):

- No digits anywhere in this module. Numbers enter an answer only as typed number parts copied
  from a handler's engine facts (hard rule three).
- Options, not orders: no wording that tells the coach what to do (hard rule eleven). Option
  lists are labelled "Options, not orders" by the drawer.
- Holes: `{name}` is a word from the facts (a team, champion, role, side, patch window);
  `{#name}` is a number from the facts, rendered by `compose` with its unit and n.
- Each piece carries its own spacing: the drawer joins parts with nothing in between.
"""

from __future__ import annotations

# Sentence templates by key. Handlers pick keys; `compose` fills the holes.
TEMPLATES: dict[str, str] = {
    # Shared.
    "no_data": "No games in this window for {subject}.",
    "no_pair": "No pro games of {subject} in this window.",
    # team_record / side_record.
    "team_record": "{team}{window}: won {#wins} and lost {#losses}, a {#win_rate} win rate.",
    "team_sides": " On blue they won {#blue}; on red {#red}.",
    "team_one_side": " On {side} they won {#side}; no games on {other}.",
    "side_record": "{team} on {side} side{window}: won {#side_wins}, a {#side_rate} win rate",
    "side_overall": " (all sides: {#all_rate}).",
    # head_to_head.
    "head_to_head": "{team} against {opp}{window}: {#games} games, {team} won {#wins} and {opp}"
    " won {#losses}.",
    # first_objective / objective_timing.
    "first_objective": "{team} took the first {objective} in {#rate} of their games.",
    "first_objective_league": " The league's first-{objective} clock is around {#league}.",
    "objective_timing": "{team} usually take their first {objective} at {#median}, the middle half"
    " between {#early} and {#late}.",
    "objective_timing_league": " Across the league the first {objective} falls around {#league}.",
    # dragon_elements.
    "dragon_intro": "{team} took {#first} of first drakes.",
    "dragon_fight": " Elements they fight for:",
    "dragon_give": " Elements they give up:",
    "dragon_none": " No element clears the Settings thresholds for fight for or give up;"
    " most taken: {most} {#most}, least taken: {least} {#least}.",
    "dragon_item": " {element} {#share}{sep}",
    # after_fight / swing.
    "after_fight": "After a won fight, what {team} did next, over {#n} fights:",
    "after_fight_option": "next in {#share} of won fights",
    "swing": "When {trigger}, what pros did next, over {#n} games; it usually comes at {#t}:",
    "swing_no_time": "When {trigger}, what pros did next, over {#n} games:",
    "swing_option": "{#share} of the time; win chance three minutes later {#win} over {#win_n}"
    " games",
    "swing_option_no_win": "{#share} of the time",
    # counters / lane_matchup.
    "counters": "Champions with the best lane win chance into {champion} {role}:",
    "counter_option": "{#p_win} lane win chance",
    "lane_matchup": "{champion} into {enemy} {role} on {side} side: {#p_win} lane win chance"
    " for {champion}.",
    "lane_matchup_gold": " Average gold difference at fifteen minutes: {#gold_diff}.",
    "lane_model_only": " No pro games of this pair, so this is the lane model's estimate only.",
    # champion_stats.
    "champion_stats": "{champion}{window}: picked in {#pick_rate} of games, banned in"
    " {#ban_rate}, presence {#presence}.",
    "champion_wins": " It won {#wins} picks, a {#win_rate} win rate.",
    # who_they_play / team_comfort.
    "who_intro": "{team}'s most used champions{window}{role_words}:",
    "who_role": " {role}:",
    "who_item": " {champion} ({#games} games, won {#wins}){sep}",
    "comfort_intro": "{team}'s signature picks{window}, by edge over other teams on the"
    " same champion:",
    "comfort_item": " {champion} won {#wins}, {#edge} on the field{sep}",
    "comfort_none": "{team} have no champion with enough games for a signature pick{window}.",
    # draft_chance.
    "draft_start": "Before any lane counts, the start for {team} on {side} against {opp} is"
    " {#start}.",
    "draft_no_picks": " No picks yet, so this is the team start only.",
    "draft_chance": "Draft chance for {team} on {side} against {opp}: {#win}, from a start of"
    " {#start}.",
    "draft_lanes": " Counted lanes: {#n_lanes} of {#n_shown}; together they move the start by"
    " {#edge}.",
    "draft_no_lanes": " No lane has enough games yet, so the chance equals the start.",
    # team_score.
    "score_overall": "{team}'s overall score: {#overall} percentile among teams.",
    "score_area": " {label} {#pct} percentile ({#value}{value_words}){sep}",
    "score_area_none": " {label} no data{sep}",
    "score_one": "{team}'s {label}: {#pct} percentile among teams, {#value}{value_words} against"
    " a league average of {#league}.",
    "score_one_no_league": "{team}'s {label}: {#pct} percentile among teams,"
    " {#value}{value_words}.",
    # explain_formula / help.
    "explain": "{definition} The Settings formula library shows it step by step.",
    "help": "Ask about a team, a champion, a lane, an objective or the draft. A few examples are"
    " below; names and patches can be typed freely.",
}

# One plain sentence per metric for explain_formula (no numbers; Settings holds the values).
FORMULAS: dict[str, str] = {
    "draft_chance": "The draft chance starts from the team start, then each lane with enough games"
    " of basis adds a fifth of its log-odds edge over the side's neutral lane.",
    "team_start": "The team start is the side's chance in an even game, moved by both teams'"
    " records on these sides against the league, pulled toward the league; when nothing links"
    " the two teams it is the side alone.",
    "usage_score": "The usage score blends a team's win rate on a champion, pulled toward the"
    " champion's role win rate, with how often they pick it, capped at a games limit.",
    "lane_estimate": "The lane estimate blends the matchup's own pro games with both players'"
    " form; it counts toward the draft once the games behind it reach the low-data line.",
    "wilson": "The Wilson interval is the range a win rate plausibly sits in given its wins and"
    " games; few games give a wide range.",
    "win_after": "Win after is the win chance three minutes after a follow-up, averaged over the"
    " pro games where that follow-up came next.",
    "option_value": "An option's value is the expected win chance after the opponent's usual"
    " replies, each weighted by how often they chose it.",
}

# Words after a score area's value (the gold and points units carry their own words).
AREA_VALUE_WORDS: dict[str, str] = {
    "early": " at fifteen minutes",
    "objectives": " first objectives",
    "teamfights": " of decided fights won",
    "vision": " wards per game",
    "comfort": " on their picks",
}

# Words for engine keys (follow-ups, triggers, objectives, score areas).
ACTION_WORDS: dict[str, str] = {
    "tower": "Tower",
    "dragon": "Dragon",
    "baron": "Baron",
    "inhibitor": "Inhibitor",
    "reset": "Reset",
    "herald": "Herald",
    "grubs": "Void grubs",
    "tower_top": "Top tower",
    "tower_mid": "Mid tower",
    "tower_bot": "Bot tower",
    "skirmish": "Skirmish",
    "reset_farm": "Reset and farm",
}
TRIGGER_WORDS: dict[str, str] = {
    "first_dragon_lost": "the first dragon is lost",
    "gold_deficit_crossed_one_thousand": "a team falls a thousand gold behind",
    "gold_lead_crossed_one_thousand": "a team goes a thousand gold ahead",
    "kill_top_before_ten": "top gets a kill before ten minutes",
    "kill_mid_before_ten": "mid gets a kill before ten minutes",
    "kill_bot_before_ten": "bot gets a kill before ten minutes",
    "death_top_before_ten": "top dies before ten minutes",
    "death_mid_before_ten": "mid dies before ten minutes",
    "death_bot_before_ten": "bot dies before ten minutes",
}
OBJECTIVE_WORDS: dict[str, str] = {
    "dragon": "dragon",
    "baron": "Baron",
    "herald": "Herald",
    "grubs": "void grubs",
    "tower": "tower",
}
HELP_EXAMPLES: tuple[str, ...] = (
    "What is their record?",
    "How does Fnatic do on red side?",
    "How often do they take first dragon?",
    "When do they take Herald?",
    "Which dragons do they fight for?",
    "What do they do after winning a fight?",
    "Who counters Rumble top?",
    "How is Azir doing?",
    "What's our draft chance?",
    "How is the draft chance computed?",
)
NO_DATA_SUBJECT = "this question"
