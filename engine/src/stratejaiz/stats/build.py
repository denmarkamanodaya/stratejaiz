"""Gold build: var/silver + var/static -> var/gold (P4). IO edge around the pure stats code.

Writes the mergeable sufficient statistics to `var/gold/suff/` (what ad-hoc ingest merges into,
PA) and the finalised tables to `var/gold/<table>.parquet`, weighted toward the newest patch.
"""

from __future__ import annotations

import json
import os
import time
from pathlib import Path
from typing import Any

import polars as pl

from stratejaiz.stats import (
    bench,
    curves,
    draft,
    dragons,
    fights,
    lane,
    maps,
    meta,
    objectives,
    profiles,
    styles,
    synergy,
    teams,
    vision,
)
from stratejaiz.stats.core import entity_weights, patch_ordinal, patch_weights
from stratejaiz.stats.inputs import Silver
from stratejaiz.stats.load import load_silver

SPAWN_CHECKS_S = {"void_grub": 360, "herald": 900, "baron": 1200}  # P4 exit spot checks


def _write(frame: pl.DataFrame, path: Path) -> int:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".parquet.tmp")
    frame.write_parquet(tmp, compression="zstd")
    os.replace(tmp, path)
    return frame.height


def newest_patch(s: Silver) -> str:
    """The reference patch for weighting: the newest patch in the data."""
    patches = s.games.filter(pl.col("patch").is_not_null()).select("patch").unique()
    return patches.sort(patch_ordinal(pl.col("patch")), descending=True)["patch"][0]


def compute_suff(s: Silver) -> dict[str, pl.DataFrame]:
    """Every sufficient-statistic table, keyed by name."""
    out: dict[str, pl.DataFrame] = {}
    out.update(lane.baseline_suff(s))
    out["matchups"] = lane.matchups_suff(s)
    out["item_lift"] = lane.item_lift_suff(s)
    out["lane_depth"] = lane.lane_depth_suff(s)
    out["gold_curves"] = curves.gold_curves_suff(s)
    out["level_curves"] = curves.level_curves_suff(s)
    out["champ_role_games"] = curves.games_per_champ_role(s)
    out["item_timing"] = curves.item_timing_suff(s)
    out["build_paths"] = curves.build_paths_suff(s)
    out.update(curves.inventory_suff(s))
    out["power_spikes"] = curves.power_spikes_suff(s)
    out.update(objectives.objective_windows_suff(s))
    out.update(objectives.ult_usage_suff(s))
    out.update(teams.team_suff(s))
    out.update(teams.head_to_head_suff(s))
    out["heatmaps"] = maps.heatmaps_suff(s)
    out["fight_spots"] = maps.fight_spots_suff(s)
    out.update(maps.jungle_paths_suff(s))
    out["jungler_location"] = maps.jungler_location_suff(s)
    out.update(maps.gank_windows_suff(s))
    out.update(draft.draft_suff(s))
    out["player_pools"] = draft.player_pools_suff(s)
    out.update(profiles.champion_profiles_suff(s))
    out.update(profiles.player_dossiers_suff(s))
    out["champion_synergy"] = synergy.champion_synergy_suff(s)
    return out


def finalise(suff: dict[str, pl.DataFrame], s: Silver, ref_patch: str) -> dict[str, pl.DataFrame]:
    """Every gold table, weighted toward `ref_patch`."""
    w = patch_weights(s.games["patch"].drop_nulls().unique().to_list(), ref_patch)
    tw = entity_weights(suff["team_games"], "team_id")  # D-74: team/player habits use own form
    pw = entity_weights(suff["player_pools"], "player_id")
    g: dict[str, pl.DataFrame] = {}
    baseline_keys = ("baseline_picks", "baseline_bans", "patch_games")
    g["champ_role_baseline"] = lane.baseline_final({k: suff[k] for k in baseline_keys}, w)
    g["champion_synergy"] = synergy.champion_synergy_final(
        suff["champion_synergy"], g["champ_role_baseline"], w
    )
    g["matchups"] = lane.matchups_final(suff["matchups"], g["champ_role_baseline"], w)
    g["item_lift"] = lane.item_lift_final(suff["item_lift"], g["matchups"], w)
    g["lane_depth_risk"] = lane.lane_depth_final(suff["lane_depth"], w)
    g["gold_curves"] = curves.gold_curves_final(suff["gold_curves"], w, by_champion=False)
    g["gold_curves_champion"] = curves.gold_curves_final(suff["gold_curves"], w, by_champion=True)
    g["level_curves"] = curves.level_curves_final(suff["level_curves"], w)
    g["item_timing"] = curves.item_timing_final(suff["item_timing"], suff["champ_role_games"], w)
    g["build_paths"] = curves.build_paths_final(suff["build_paths"], suff["champ_role_games"], w)
    inv = {k: suff[k] for k in ("inventory_items", "inventory_games", "inventory_sizes")}
    g["inventory_by_minute"] = curves.inventory_final(inv, w, by_enemy=False)
    pairs = g["matchups"].filter(~pl.col("low_data")).select("champion", "role", "enemy")
    g["inventory_by_minute_vs"] = curves.inventory_final(inv, w, by_enemy=True).join(
        pairs, on=["champion", "role", "enemy"]
    )
    g["power_spikes"] = curves.power_spikes_final(suff["power_spikes"], w)
    ow = ("objective_first_hist", "objective_first_team_hist", "team_games")
    g["objective_windows"] = objectives.objective_windows_final({k: suff[k] for k in ow}, w, tw)
    ult = {k: suff[k] for k in ("ult_casts", "ult_first_hist")}
    g["ult_usage"] = objectives.ult_usage_final(ult, w, s.champions, ref_patch)
    tsuff = {k: suff[k] for k in ("team_summary", "team_first_hist", "team_champ_roles")}
    g["team_tendencies"] = teams.team_tendencies_final(tsuff, tw)
    g["team_identity"] = teams.team_identity_final(tsuff, tw, ref_patch)
    g["head_to_head"] = teams.head_to_head_final(
        {k: suff[k] for k in ("h2h_summary", "h2h_picks", "h2h_game_bans")}, w
    )
    g["heatmaps"] = maps.heatmaps_final(suff["heatmaps"], w)
    g["fight_spots"] = maps.heatmaps_final(suff["fight_spots"], w)  # same shape, blue view
    g["team_styles"] = styles.team_styles(s)  # raw counts from silver, all patches (D-139)
    jsuff = {
        k: suff[k] for k in ("jungle_start", "jungle_path3", "jungle_first_gank", "jungle_games")
    }
    g["jungle_paths"] = maps.jungle_paths_final(jsuff, pw, by="player")
    g["jungle_paths_team"] = maps.jungle_paths_final(jsuff, tw, by="team")
    g["jungler_location_priors"] = maps.jungler_location_final(
        suff["jungler_location"], pw, by="player"
    )
    g["jungler_location_priors_team"] = maps.jungler_location_final(
        suff["jungler_location"], tw, by="team"
    )
    g["gank_windows"] = maps.gank_windows_final(
        {k: suff[k] for k in ("gank_hits", "gank_games")}, tw
    )
    dsuff = {
        k: suff[k]
        for k in (
            "draft_team_phase",
            "draft_team_slot",
            "draft_league_slot",
            "draft_team_games",
            "draft_league_games",
        )
    }
    g["draft_priority"] = draft.draft_priority_final(dsuff, tw)
    g["draft_priors"] = draft.draft_priors_final(dsuff, w, tw)
    g["player_pools"] = draft.player_pools_final(suff["player_pools"], pw)
    g["draft_responses"] = draft.draft_responses_table(s)
    g["meta_context"] = draft.meta_context_final({k: suff[k] for k in baseline_keys})
    g["champion_profiles"] = profiles.champion_profiles_final(
        {k: suff[k] for k in ("profile_main", "profile_scaling")},
        w,
        suff["matchups"],
        g["power_spikes"],
        g["ult_usage"],
        s.champions,
        ref_patch,
    )
    dos = (
        "dossier_games",
        "dossier_death_zones",
        "dossier_first_item",
        "dossier_first_r",
        "dossier_roam",
    )
    g["player_dossiers"] = profiles.player_dossiers_final(
        {k: suff[k] for k in dos}, pw, g["player_pools"], g["jungle_paths"]
    )
    g["teams"] = meta.teams_table(s)
    g["rosters"] = meta.rosters_table(s)
    g["champion_stats"] = meta.champion_stats_table(s.games, s.participants, s.draft)
    g["patch_games"] = meta.patch_games_table(s.games)
    g["team_champion_stats"] = meta.team_champion_stats_table(s.games, s.participants, s.draft)
    g["org_matchups"] = meta.org_matchups_table(
        s.games, s.participants, s.team_frames, s.objectives
    )
    g["org_rosters"] = meta.org_rosters_table(s.games, s.participants)
    g["h2h_champions"] = meta.h2h_champions_table(s.games, s.participants)
    g["team_role_champions"] = meta.team_role_champions_table(s.games, s.participants)
    g.update(vision.vision_tables(s))
    g.update(dragons.drake_tables(s))
    g.update(dragons.herald_tables(s))
    g.update(fights.baron_tables(s))
    g.update(fights.fight_tables(s))
    g["player_bench"] = bench.bench_table(s)
    return g


def spot_checks(objective_windows: pl.DataFrame) -> dict[str, Any]:
    """Earliest first-objective clocks must respect spawn times (P4 exit)."""
    glob = objective_windows.filter(pl.col("team_id") == "*")
    out = {}
    for objective, spawn in SPAWN_CHECKS_S.items():
        earliest = glob.filter(pl.col("objective") == objective)["earliest_s"].to_list()
        out[objective] = {
            "earliest_s": earliest[0] if earliest else None,
            "spawn_s": spawn,
            "ok": bool(earliest) and earliest[0] >= spawn,
        }
    return out


def build_gold(var_dir: Path) -> dict[str, Any]:
    """Compute, finalise and write every gold table. Returns the report (counts and checks)."""
    start = time.monotonic()
    s = load_silver(var_dir)
    ref = newest_patch(s)
    suff = compute_suff(s)
    gold = finalise(suff, s, ref)
    out = var_dir / "gold"
    suff_rows = {
        name: _write(frame, out / "suff" / f"{name}.parquet") for name, frame in suff.items()
    }
    rows = {name: _write(frame, out / f"{name}.parquet") for name, frame in gold.items()}
    report = {
        "ref_patch": ref,
        "seconds": round(time.monotonic() - start, 1),
        "tables": rows,
        "suff_tables": suff_rows,
        "spot_checks": spot_checks(gold["objective_windows"]),
    }
    (out / "report.json").write_text(json.dumps(report, indent=1), encoding="utf-8")
    return report
