"""Silver tables, zones and role inference on synthetic frames (P2 exit: unit tests)."""

import polars as pl
import pytest

from stratejaiz.model import roles, silver
from stratejaiz.model.zones import zone_of


@pytest.mark.parametrize(
    ("x", "y", "zone"),
    [
        (500, 500, "fountain"),
        (14000, 14200, "fountain"),
        (3000, 3000, "base_blue"),
        (12000, 12000, "base_red"),
        (1300, 10600, "top_lane"),  # blue top outer turret
        (4200, 13600, "top_lane"),  # red top outer turret
        (10650, 1300, "bot_lane"),  # blue bot outer turret
        (6300, 6650, "mid_lane"),  # blue mid outer turret
        (4800, 9800, "top_river"),
        (9800, 4900, "bot_river"),
        (3800, 7500, "jungle_blue_top"),
        (7800, 3500, "jungle_blue_bot"),
        (7000, 11300, "jungle_red_top"),
        (11000, 7200, "jungle_red_bot"),
        (None, 100, None),
    ],
)
def test_zone_lookup(x, y, zone):
    assert zone_of(x, y) == zone


def _events(rows):
    cols = {"game_id": pl.String, "clock_s": pl.Int64, "type": pl.String,
            "actor_type": pl.String, "actor_id": pl.String, "actor_team_id": pl.String,
            "target_type": pl.String, "target_id": pl.String, "target_name": pl.String,
            "x": pl.Float64, "y": pl.Float64, "target_x": pl.Float64, "target_y": pl.Float64,
            "reverted": pl.Boolean, "assists": pl.List(pl.String)}  # fmt: skip
    defaults = {"reverted": False, "assists": []}
    full = [{c: r.get(c, defaults.get(c)) for c in cols} for r in rows]
    return pl.DataFrame(full, schema=cols, orient="row")


def test_objectives_parse_plates_in_both_patch_formats_and_tower_ids():
    ev = _events([
        {"game_id": "G", "clock_s": 300, "type": "player-completed-destroyTurretPlateTop",
         "actor_type": "player", "actor_id": "p", "actor_team_id": "A"},
        {"game_id": "G", "clock_s": 400, "type": "team-completed-destroyTurretPlateBot2",
         "actor_type": "team", "actor_id": "A", "actor_team_id": "A"},
        {"game_id": "G", "clock_s": 500, "type": "player-destroyed-tower", "actor_type": "player",
         "actor_id": "p", "actor_team_id": "A", "target_id": "red-turret-mid-2"},
    ])  # fmt: skip

    out = silver.objectives(ev)

    got = out.select("objective", "lane", "subtype", "player_id").rows()
    assert got == [
        ("plate", "top", None, "p"),
        ("plate", "bot", "2", None),
        ("tower", "mid", "2", "p"),
    ]


def test_objectives_keep_every_atakhan_form_including_thornbound():
    forms = ("Voracious", "Ruinous", "Thornbound")
    ev = _events([
        {"game_id": "G", "clock_s": 1300 + i, "type": f"team-completed-slay{form}Atakhan",
         "actor_type": "team", "actor_id": "A", "actor_team_id": "A"}
        for i, form in enumerate(forms)
    ])  # fmt: skip

    out = silver.objectives(ev)

    assert out.select("objective", "subtype").rows() == [("atakhan", f) for f in forms]


def test_purchases_fill_names_from_other_games_and_drop_undone_buys():
    ev = _events([
        {"game_id": "G1", "clock_s": 5, "type": "player-purchased-item", "actor_id": "p",
         "target_type": "item", "target_id": "i1", "target_name": "World Atlas"},
        {"game_id": "G2", "clock_s": 6, "type": "player-purchased-item", "actor_id": "q",
         "target_type": "item", "target_id": "i1"},
        {"game_id": "G2", "clock_s": 7, "type": "player-purchased-item", "actor_id": "q",
         "target_type": "item", "target_id": "i2", "target_name": "Boots", "reverted": True},
    ])  # fmt: skip

    out = silver.purchases(ev)

    expected = [("G1", "World Atlas", "buy"), ("G2", "World Atlas", "buy")]
    assert out.select("game_id", "item", "kind").rows() == expected


def test_frames_take_the_latest_snapshot_at_or_before_each_30s_tick():
    games = pl.DataFrame({"game_id": ["G"], "duration_s": [60]})
    parts = pl.DataFrame({"game_id": ["G"], "player_id": ["p"], "team_id": ["A"]})
    snaps = pl.DataFrame({
        "game_id": ["G", "G"], "player_id": ["p", "p"], "clock_s": [10, 40],
        "total_gold": [600, 900], "money": [100, 50], "xp": [10, 90],
        "kills": [0, 1], "deaths": [0, 0], "assists": [0, 0],
    })  # fmt: skip
    ev = _events([
        {"game_id": "G", "clock_s": 35, "type": "player-completed-increaseLevel",
         "actor_type": "player", "actor_id": "p", "x": 7000.0, "y": 7000.0},
    ])  # fmt: skip

    out = silver.frames(games, parts, snaps, ev)

    assert out.select("t", "total_gold", "level", "zone").rows() == [
        (0, 0, 1, None),
        (30, 600, 1, None),
        (60, 900, 2, "mid_lane"),
    ]


def test_fearless_lock_set_holds_every_champion_picked_earlier_in_the_series():
    games = pl.DataFrame({"game_id": ["G1", "G2", "G3"], "series_id": ["S"] * 3,
                          "game_number": [1, 2, 3], "blue_team_id": ["A", "B", "A"]})  # fmt: skip
    draft = pl.DataFrame({
        "game_id": ["G1", "G1", "G1", "G2", "G2", "G3"],
        "seq": [1, 2, 3, 1, 2, 1],
        "team_id": ["A", "B", "A", "B", "A", "A"],
        "action": ["ban", "pick", "pick", "pick", "pick", "pick"],
        "champion": ["Zed", "Ahri", "Jinx", "Vi", "Lux", "Rell"],
    })  # fmt: skip

    out = silver.series_draft(games, draft).sort("game_number")

    assert out["fearless_locked"].to_list() == [[], ["Ahri", "Jinx"], ["Ahri", "Jinx", "Lux", "Vi"]]
    assert out["bans"].to_list()[0] == ["Zed"]
    assert out["blue_picks"].to_list()[1] == ["Vi"]


def _team(game, champs, **evidence):
    """Five players p0..p4 with zero evidence, then per-player overrides."""
    base = {"camps": 0, "support": 0, "pos_n": 10, "struct_top": 0, "struct_mid": 0,
            "struct_bot": 0, "pos_top": 0, "pos_mid": 0, "pos_bot": 0}  # fmt: skip
    rows = []
    for i, champ in enumerate(champs):
        rows.append({"game_id": game, "team_id": "A", "player_id": f"p{i}", "champion": champ,
                     **base, **evidence.get(f"p{i}", {})})  # fmt: skip
    return rows


def test_role_assignment_uses_camps_support_item_and_lane_evidence():
    rows = _team("G", ["Gnar", "Vi", "Azir", "Ezreal", "Rell"],
                 p0={"pos_top": 8, "struct_top": 1}, p1={"camps": 7},
                 p2={"pos_mid": 9}, p3={"pos_bot": 7, "struct_bot": 2},
                 p4={"support": 1, "pos_bot": 6})  # fmt: skip

    out = roles.assign_roles(pl.DataFrame(rows))

    assert out["role"].to_list() == ["top", "jungle", "mid", "bot", "support"]
    assert out["role_conf"][0] > 0


def test_champion_prior_outweighs_weak_lane_swap_evidence():
    # Positions lean the wrong way (Gnar a bit mid, Azir a bit top, as in a lane swap);
    # the prior says Gnar is top and Azir mid, and must win.
    rows = _team("G", ["Gnar", "Vi", "Azir", "Ezreal", "Rell"],
                 p0={"pos_mid": 2}, p1={"camps": 7}, p2={"pos_top": 2},
                 p3={"pos_bot": 7}, p4={"support": 1})  # fmt: skip
    prior = {("Gnar", "top"): 0.9, ("Gnar", "mid"): 0.05, ("Azir", "mid"): 0.9,
             ("Azir", "top"): 0.05}  # fmt: skip

    out = roles.assign_roles(pl.DataFrame(rows), prior)

    assert dict(zip(out["champion"], out["role"], strict=True))["Gnar"] == "top"
    assert dict(zip(out["champion"], out["role"], strict=True))["Azir"] == "mid"


def test_main_role_share_counts_players_below_95_percent():
    assigned = pl.DataFrame({
        "player_id": ["a"] * 10 + ["b"] * 10,
        "role": ["mid"] * 10 + ["top"] * 9 + ["mid"],
    })  # fmt: skip

    share = roles.main_role_share(assigned)

    assert share["pooled_share"] == 0.95
    assert share["players_below_95"] == 1


def test_excluded_games_flags_rosters_short_games_and_impossible_baron_clocks():
    box = pl.DataFrame({
        "game_id": ["G1"] * 10 + ["G2"] * 10 + ["G3"] * 10 + ["G4"] * 10,
        "team_id": (["A"] * 5 + ["B"] * 5) + (["A"] * 6 + ["B"] * 4) + (["A"] * 5 + ["B"] * 5) * 2,
        "played": [True] * 40,
        "duration_s": [1800] * 20 + [300] * 10 + [1900] * 10,
    })  # fmt: skip
    events = pl.DataFrame({
        "game_id": ["G1", "G4"], "type": ["player-completed-slayBaron"] * 2, "clock_s": [1500, 190],
    })  # fmt: skip

    out = silver.excluded_games(box, events)

    assert out.rows() == [("G2", "roster"), ("G3", "short"), ("G4", "clock")]
