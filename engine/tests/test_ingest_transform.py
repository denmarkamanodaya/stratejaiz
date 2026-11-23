"""Bronze transform rules on synthetic envelopes (docs/phases/phase-1-ingest.md, task 6)."""

from feed_builder import BLUE, RED, clock_only, ended, envelope, event, full_game, started
from stratejaiz.ingest.transform import kda_mismatches, merge_state, transform_series


def _purchase(eid, game, clock, pid, item_id, name=None, pos=(400.0, 400.0)):
    return event(
        "player-purchased-item",
        id=eid,
        actor={"id": pid, "state": {"teamId": BLUE, "game": {
            "position": {"x": pos[0], "y": pos[1]},
            "inventory": {"items": [{"id": item_id, "name": "Long Sword"}]}}}},
        target={"id": item_id, "state": {"name": name}},
        state_games=[clock_only(game, clock)],
    )  # fmt: skip


def _kill(eid, game, clock, killer, victim, assist_totals):
    """A kill whose partial state raises the listed players' running `killAssistsGiven`."""
    players = [{"id": p, "killAssistsGiven": n} for p, n in assist_totals.items()]
    return event(
        "player-killed-player",
        id=eid,
        actor={"id": killer,
               "state": {"teamId": BLUE, "game": {"position": {"x": 7000.0, "y": 7000.0}}}},
        target={"id": victim, "state": {"game": {"position": {"x": 7100.0, "y": 7100.0}}}},
        state_games=[{"id": game, "clock": {"currentSeconds": clock},
                      "teams": [{"id": BLUE, "players": players}]}],
    )  # fmt: skip


def test_rolled_back_game_is_dropped_and_the_replayed_game_kept():
    envs = [
        envelope(1, started("G1")),
        envelope(2, event("series-!started-game", target={"id": "G1"})),
        envelope(3, started("G2")),
        envelope(4, ended("G2", 1500, BLUE)),
    ]

    out = transform_series("S1", envs)

    assert {r["game_id"] for r in out.final_box} == {"G2"}
    assert all(r["game_id"] == "G2" for r in out.events)
    assert out.report["rolled_back_games"] == ["G1"]


def test_unplayed_game_slots_in_series_state_are_not_games():
    phantom = full_game("G9", 0, seq=2, started=False)
    envs = [
        envelope(1, started("G1")),
        envelope(2, event("series-ended-game", target={"id": "G1"},
                          state_games=[full_game("G1", 1500, finished=True, winner=RED), phantom])),
    ]  # fmt: skip

    out = transform_series("S1", envs)

    assert {r["game_id"] for r in out.final_box} == {"G1"}
    assert out.report["games"] == 1


def test_clock_carries_forward_when_an_event_has_no_state():
    no_state = event("player-used-ability", actor={"id": "b1"}, target={"id": "x-r"})
    envs = [
        envelope(1, started("G1")),
        envelope(2, event("player-used-ability", actor={"id": "b1"}, target={"id": "x-r"},
                          state_games=[clock_only("G1", 321)])),
        envelope(3, no_state),
        envelope(4, ended("G1", 1500, BLUE)),
    ]  # fmt: skip

    out = transform_series("S1", envs)

    clocks = [r["clock_s"] for r in out.events if r["type"] == "player-used-ability"]
    assert clocks == [321, 321]


def test_undo_reverts_the_purchase_named_by_reverted_event_id():
    envs = [
        envelope(1, started("G1")),
        envelope(2, _purchase("p1", "G1", 60, "b1", "item-1055", name="Doran's Blade")),
        envelope(3, _purchase("p2", "G1", 61, "b1", "item-1055", name="Doran's Blade")),
        envelope(4, event("player-!purchased-item", id="u1", revertedEventId="p1",
                          actor={"id": "b1"}, target={"id": "item-1055"})),
        envelope(5, ended("G1", 1500, BLUE)),
    ]  # fmt: skip

    out = transform_series("S1", envs)

    reverted = {
        r["event_id"]: r["reverted"] for r in out.events if r["event_id"] in {"p1", "p2", "u1"}
    }
    assert reverted == {"p1": True, "p2": False, "u1": True}


def test_undo_without_a_known_event_id_reverts_the_latest_matching_purchase():
    envs = [
        envelope(1, started("G1")),
        envelope(2, _purchase("p1", "G1", 60, "b1", "item-1055")),
        envelope(3, _purchase("p2", "G1", 61, "b1", "item-1055")),
        envelope(4, event("player-!purchased-item", id="u1", revertedEventId="missing",
                          actor={"id": "b1"}, target={"id": "item-1055"})),
        envelope(5, ended("G1", 1500, BLUE)),
    ]  # fmt: skip

    out = transform_series("S1", envs)

    reverted = {r["event_id"]: r["reverted"] for r in out.events if r["event_id"] in {"p1", "p2"}}
    assert reverted == {"p1": False, "p2": True}


def test_item_names_are_filled_from_inventory_and_fountain_positions_are_flagged():
    envs = [
        envelope(1, started("G1")),
        envelope(2, _purchase("p1", "G1", 60, "b1", "item-1036", name=None, pos=(400.0, 500.0))),
        envelope(3, _purchase("p2", "G1", 900, "b1", "item-1036", name=None, pos=(7000.0, 7000.0))),
        envelope(4, ended("G1", 1500, BLUE)),
    ]

    out = transform_series("S1", envs)

    rows = {r["event_id"]: r for r in out.events if r["event_id"] in {"p1", "p2"}}
    assert rows["p1"]["target_name"] == "Long Sword"
    assert (rows["p1"]["in_base"], rows["p2"]["in_base"]) == (True, False)


def test_assists_kills_and_deaths_replay_to_the_final_box():
    final = {"b1": {"kills": 2}, "b2": {"killAssistsGiven": 2}, "b3": {"killAssistsGiven": 1},
             "r1": {"deaths": 2}, "r2": {"deaths": 1}}  # fmt: skip
    envs = [
        envelope(1, started("G1")),
        envelope(2, _kill("k1", "G1", 300, "b1", "r1", {"b2": 1, "b3": 1})),
        envelope(3, _kill("k2", "G1", 600, "b1", "r1", {"b2": 2, "b3": 1})),
        envelope(4, event("team-killed-player", actor={"id": BLUE}, target={"id": "r2"},
                          state_games=[clock_only("G1", 700)])),
        envelope(5, ended("G1", 1500, BLUE, stats=final)),
    ]  # fmt: skip

    out = transform_series("S1", envs)

    kills = [r for r in out.events if r["type"] == "player-killed-player"]
    assert [r["assists"] for r in kills] == [["b2", "b3"], ["b2"]]
    assert out.report["kda_mismatches"] == []


def test_kda_check_reports_a_missing_death():
    events = [{"type": "player-killed-player", "game_id": "G", "actor_id": "a",
               "target_id": "v", "assists": []}]  # fmt: skip
    box = [
        {"game_id": "G", "player_id": "v", "played": True, "kills": 0, "deaths": 2, "assists": 0}
    ]

    assert kda_mismatches(events, box) == ["G:v:deaths:1:2"]


def test_bench_substitute_is_not_played_and_not_snapshotted():
    bench = {"id": "b6", "character": {"name": ""}, "participationStatus": "inactive",
             "totalMoneyEarned": 0}  # fmt: skip
    envs = [
        envelope(1, event("series-started-game", target={"id": "G1"}, full=True,
                          state_games=[full_game("G1", 0, extra_players={BLUE: [bench]})])),
        envelope(2, event("series-ended-game", target={"id": "G1"},
                          state_games=[full_game("G1", 1500, finished=True, winner=BLUE,
                                                 extra_players={BLUE: [bench]})])),
    ]  # fmt: skip

    out = transform_series("S1", envs)

    box = {r["player_id"]: r["played"] for r in out.final_box}
    assert box["b6"] is False
    assert out.report["teams_not_5_players"] == []
    assert "b6" not in {r["player_id"] for r in out.player_snapshots}


def test_snapshots_are_taken_once_per_ten_seconds_with_merged_state():
    money = {"id": "G1", "clock": {"currentSeconds": 12},
             "teams": [{"id": BLUE, "players": [{"id": "b1", "money": 900}]}]}  # fmt: skip
    envs = [
        envelope(1, started("G1")),
        envelope(2, event("player-used-ability", actor={"id": "b1"}, target={"id": "x-r"},
                          state_games=[money])),
        envelope(3, event("player-used-ability", actor={"id": "b1"}, target={"id": "x-r"},
                          state_games=[clock_only("G1", 15)])),
        envelope(4, event("player-used-ability", actor={"id": "b1"}, target={"id": "x-r"},
                          state_games=[clock_only("G1", 21)])),
        envelope(5, ended("G1", 1500, BLUE)),
    ]  # fmt: skip

    out = transform_series("S1", envs)

    b1 = [(r["clock_s"], r["money"]) for r in out.player_snapshots if r["player_id"] == "b1"]
    assert b1 == [(0, 500), (12, 900), (21, 900)]


def test_draft_rows_come_ordered_from_the_final_game_state():
    out = transform_series("S1", [envelope(1, started("G1")), envelope(2, ended("G1", 900, RED))])

    assert [(r["action"], r["champion"]) for r in out.draft] == [
        ("ban", "Banned"),
        ("pick", "Champ-b1"),
    ]


def test_merge_state_merges_players_by_id_and_replaces_other_lists():
    base = {"teams": [{"id": "T", "players": [{"id": "p", "kills": 1, "items": [1, 2]}]}]}
    patch = {"teams": [{"id": "T", "players": [{"id": "p", "items": [3]}, {"id": "q"}]}]}

    merged = merge_state(base, patch)

    players = merged["teams"][0]["players"]
    assert players == [{"id": "p", "kills": 1, "items": [3]}, {"id": "q"}]


def test_clock_spikes_are_ignored_and_the_last_valid_clock_carries_forward():
    envs = [
        envelope(1, started("G1")),
        envelope(2, event("player-used-ability", actor={"id": "b1"}, target={"id": "x-r"},
                          state_games=[clock_only("G1", 300)])),
        envelope(3, event("player-used-ability", actor={"id": "b1"}, target={"id": "x-r"},
                          state_games=[clock_only("G1", 752662)])),
        envelope(4, ended("G1", 1500, BLUE)),
    ]  # fmt: skip

    out = transform_series("S1", envs)

    clocks = [r["clock_s"] for r in out.events if r["type"] == "player-used-ability"]
    assert clocks == [300, 300]
    assert out.report["clock_spikes_ignored"] == 1
