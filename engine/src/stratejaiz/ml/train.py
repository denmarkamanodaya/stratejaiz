"""`stratejaiz train`: fit M1-M5 and M7, evaluate on the 16.7+ holdout, refit on all data and
save the served models to var/models/ (P5). IO edge; the model code lives in its own modules.

Protocol: every model is fitted on patches before 16.7 and scored on 16.7+ (series never
straddle the split), then refitted on all games for serving. Metrics are aggregates only.
"""

from __future__ import annotations

import json
import pickle
import time
from pathlib import Path
from typing import Any

import numpy as np
import polars as pl
from sklearn.metrics import log_loss, mean_squared_error

from stratejaiz.ml import (
    actions,
    features,
    fm,
    matchup,
    metrics,
    policy,
    spikes,
    state_index,
    winprob,
)
from stratejaiz.stats import lane
from stratejaiz.stats.core import patch_ordinal, patch_weights
from stratejaiz.stats.inputs import Silver, completed_buys, players, subset, zone_of_kill
from stratejaiz.stats.load import load_silver

M4_K = 300  # neighbours for action values (k = 50 is too few for rare actions like Baron)
SANITY_STATES = 200
LATE_S = 1200
SEED = 20261123
LANE_OF_ZONE = {"top_lane": "top", "mid_lane": "mid", "bot_lane": "bot"}


def _logit(p: np.ndarray) -> np.ndarray:
    p = np.clip(p, 1e-6, 1 - 1e-6)
    return np.log(p / (1 - p))


def _save(obj: Any, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("wb") as fh:
        pickle.dump(obj, fh)


def _timed_ms(fn: Any, repeat: int = 200) -> float:
    start = time.perf_counter()
    for _ in range(repeat):
        fn()
    return round((time.perf_counter() - start) * 1000 / repeat, 3)


def _states(s: Silver) -> pl.DataFrame:
    sf = features.state_frame(s.team_frames, s.games)
    comp = fm.comps(s.participants)
    return sf.join(comp, on=["game_id", "team_id"]).join(
        comp.rename({"team_id": "enemy_id", "comp": "e_comp"}), on=["game_id", "enemy_id"]
    )


def _m1(
    sf: pl.DataFrame, ho: np.ndarray, out: Path
) -> tuple[winprob.WinProb, dict[str, Any], dict[str, Any]]:
    tr, te = sf.filter(pl.Series(~ho)), sf.filter(pl.Series(ho))
    xtr, xte = features.matrix(tr), features.matrix(te)
    ytr, yte = tr["label"].to_numpy(), te["label"].to_numpy()
    m1_tr, info_tr = winprob.fit_winprob(xtr, ytr, tr["series_id"].to_numpy())
    base = winprob.fit_baseline(xtr, ytr, features.decay_weights(tr["patch_o"].to_numpy()))
    r_m1 = metrics.binary_report(yte, m1_tr.predict(xte))
    r_base = metrics.binary_report(yte, winprob.predict_baseline(base, xte))
    r_m1["by_5min"] = metrics.by_bucket(yte, m1_tr.predict(xte), te["t"].to_numpy())
    m1_all, info_all = winprob.fit_winprob(
        features.matrix(sf), sf["label"].to_numpy(), sf["series_id"].to_numpy()
    )
    _save(m1_all, out / "m1.pkl")
    _save(base, out / "m1_baseline.pkl")
    report = {
        "holdout": r_m1,
        "baseline_holdout": r_base,
        "improvement_vs_baseline": round(1 - r_m1["log_loss"] / r_base["log_loss"], 4),
        "target_improvement": 0.05,
        "cv_grid": info_tr["grid"],
        "chosen": info_all["chosen"],
    }
    offsets = {
        "train_oof": _logit(info_tr["oof"]),
        "holdout": _logit(m1_tr.model.predict_proba(xte)[:, 1]),
        "all_oof": _logit(info_all["oof"]),
        "m1_train": m1_tr,
    }
    return m1_all, offsets, report


def _m2(s: Silver, out: Path) -> dict[str, Any]:
    lanes = matchup.lanes(s.participants, s.games, s.frames).with_columns(
        patch_o=patch_ordinal(pl.col("patch"))
    )
    ho = features.is_holdout(lanes)
    tr, te = lanes.filter(pl.Series(~ho)), lanes.filter(pl.Series(ho))
    model, info = matchup.fit_matchup(tr, np.ones(tr.height))
    train_games = s.games.join(tr.select("game_id").unique(), on="game_id")["game_id"].to_list()
    st = subset(s, train_games)
    ref = max(
        st.games["patch"].drop_nulls().unique().to_list(),
        key=lambda p: tuple(map(int, p.split("."))),
    )
    w4 = patch_weights(st.games["patch"].drop_nulls().unique().to_list(), ref)
    base = lane.baseline_final(lane.baseline_suff(st), w4)
    table = lane.matchups_final(lane.matchups_suff(st), base, w4)
    y = te["won"].to_numpy()
    ll_model = float(log_loss(y, model.predict_win(te), labels=[0, 1]))
    ll_table = float(log_loss(y, matchup.table_predict(te, table, base), labels=[0, 1]))
    ll_side = float(log_loss(y, np.full(te.height, tr["won"].mean()), labels=[0, 1]))
    has = te["gd15"].is_not_null().to_numpy()
    gd_true = te["gd15"].to_numpy()[has].astype(float)
    gd_table = (
        te.join(
            table.select("role", "champion", "enemy", pl.col("gd15").alias("t_gd15")),
            on=["role", "champion", "enemy"],
            how="left",
        )["t_gd15"]
        .fill_null(0.0)
        .to_numpy()[has]
    )
    winner = "M2" if ll_model < ll_table else "P4 table"
    served, served_info = matchup.fit_matchup(lanes, np.ones(lanes.height))
    _save(served, out / "m2.pkl")
    return {
        "holdout_lanes": int(te.height),
        "log_loss_m2": round(ll_model, 5),
        "log_loss_p4_table": round(ll_table, 5),
        "log_loss_side_only": round(ll_side, 5),
        "winner": winner,
        "gd15_rmse_m2": round(
            float(mean_squared_error(gd_true, model.predict_gd15(te)[has]) ** 0.5), 1
        ),
        "gd15_rmse_p4_table": round(float(mean_squared_error(gd_true, gd_table) ** 0.5), 1),
        "cv": info["grid"],
        "served_C": served_info["C"],
        "pair_terms": served_info["pair_terms"],
        "latency_ms": _timed_ms(lambda: served.predict_win(te.head(1)), 50),
    }


def _m3_m4(
    s: Silver, sf: pl.DataFrame, m1_all: winprob.WinProb, out: Path
) -> tuple[np.ndarray, dict[str, Any]]:
    x = features.matrix(sf)
    index = state_index.build_index(sf)
    index.save(out / "m3_index.npz")
    sf.select("game_id", "series_id", "team_id", "enemy_id", "t", "label").write_parquet(
        out / "m3_rows.parquet"
    )
    probe = int(len(x) // 2)
    m3_ms = _timed_ms(lambda: index.query(x[probe], int(sf["t"][probe])))
    wp = m1_all.predict(x)
    labels = actions.action_labels(sf, s.objectives, s.kills)
    delta = actions.future_wp(sf, wp) - wp
    series = sf["series_id"].to_numpy()
    labels.with_columns(
        wp=pl.Series(wp), dwp=pl.Series(delta), series_id=pl.Series(series)
    ).write_parquet(out / "m4_labels.parquet")
    kills = zone_of_kill(s).with_columns(
        lane=pl.col("zone").replace_strict(LANE_OF_ZONE, default=None)
    )
    rows = actions.trigger_rows(sf, labels, delta, s.objectives, kills, wp)
    triggers = actions.trigger_tables(rows)
    triggers.write_parquet(out / "m4_triggers.parquet")
    actions.trigger_team_tables(rows).write_parquet(out / "m4_trigger_teams.parquet")
    rng = np.random.default_rng(SEED)
    t = sf["t"].to_numpy()
    pick = rng.choice(np.where(t >= LATE_S)[0], SANITY_STATES, replace=False)
    shown = positive = 0
    for r in pick:
        rows, _ = index.query(x[r], int(t[r]), k=M4_K)
        baron = actions.action_values(rows, labels, delta, series, rng=np.random.default_rng(SEED))[
            0
        ]
        if baron["shown"]:
            shown += 1
            positive += baron["dwp"] > 0
    reset = labels["reset_farm"].to_numpy()
    enemy_row = (
        sf.select("game_id", "team_id", "t")
        .with_row_index("row")
        .join(
            sf.select("game_id", pl.col("enemy_id").alias("team_id"), "t").with_row_index("erow"),
            on=["game_id", "team_id", "t"],
        )
    )
    er = np.full(sf.height, 0)
    er[enemy_row["row"].to_numpy()] = enemy_row["erow"].to_numpy()
    quiet = reset & reset[er]
    m4 = {
        "baron_positive_share": round(positive / shown, 4) if shown else None,
        "baron_states": shown,
        "reset_farm_dwp_mean": round(float(delta[reset].mean()), 4),
        "quiet_dwp_mean": round(float(delta[quiet].mean()), 4),
        "quiet_rows": int(quiet.sum()),
        "action_rates": {a: round(float(labels[a].mean()), 4) for a in actions.ACTIONS},
        "triggers": triggers.select("trigger", "n", pl.col("dwp_mean").round(4)).to_dicts(),
    }
    return wp, {"m3": {"rows": len(x), "query_ms": m3_ms}, "m4": m4}


def _m5(
    sf: pl.DataFrame, ho: np.ndarray, offsets: dict[str, Any], m1_holdout_ll: float, out: Path
) -> dict[str, Any]:
    def encode(enc: fm.Encoder, frame: pl.DataFrame) -> tuple[np.ndarray, np.ndarray]:
        empty = np.zeros((frame.height, 0))
        return enc.encode(
            empty, frame["comp"].to_list(), frame["e_comp"].to_list(), frame["t"].to_numpy()
        )

    tr, te = sf.filter(pl.Series(~ho)), sf.filter(pl.Series(ho))
    enc = fm.build_encoder(np.zeros((tr.height, 0)), tr["comp"].to_list(), tr["e_comp"].to_list())
    itr, vtr = encode(enc, tr)
    ite, vte = encode(enc, te)
    weights = fm.game_weights((tr["game_id"] + tr["team_id"]).to_numpy())
    model, cal, info = fm.fit_fm(
        itr,
        vtr,
        tr["label"].to_numpy().astype(float),
        offsets["train_oof"],
        enc.size,
        tr["series_id"].to_numpy(),
        weights,
    )
    p5 = np.clip(cal.predict(model.predict(ite, vte, offsets["holdout"])), 1e-6, 1 - 1e-6)
    ll5 = float(log_loss(te["label"].to_numpy(), p5, labels=[0, 1]))
    served = ll5 < m1_holdout_ll
    enc_all = fm.build_encoder(
        np.zeros((sf.height, 0)), sf["comp"].to_list(), sf["e_comp"].to_list()
    )
    ia, va = encode(enc_all, sf)
    model_all, cal_all, _ = fm.fit_fm(
        ia,
        va,
        sf["label"].to_numpy().astype(float),
        offsets["all_oof"],
        enc_all.size,
        sf["series_id"].to_numpy(),
        fm.game_weights((sf["game_id"] + sf["team_id"]).to_numpy()),
    )
    fm.save_fm(out / "m5_fm.npz", model_all, enc_all)
    _save(cal_all, out / "m5_calibrator.pkl")
    duos = [
        (a, b)
        for comp in sf.unique(["game_id", "team_id"])["comp"].to_list()
        for a in comp
        for b in comp
        if a.endswith("|bot") and b.endswith("|support")
    ]
    syn = pl.DataFrame(fm.duo_synergy(model_all, enc_all, sorted(set(duos))))
    syn.write_parquet(out / "m5_duo_synergy.parquet")
    return {
        "holdout_log_loss_m5": round(ll5, 5),
        "holdout_log_loss_m1": round(m1_holdout_ll, 5),
        "served": "M5" if served else "M1",
        "fit": {k: v for k, v in info.items() if k != "valid_log_loss"},
        "duo_pairs": syn.height,
    }


def _m7(s: Silver, sf: pl.DataFrame, ho: np.ndarray, out: Path) -> dict[str, Any]:
    labels = actions.action_labels(sf, s.objectives, s.kills)
    y = policy.action_codes(labels["primary"])
    x = features.matrix(sf)
    teams = sf["team_id"].to_list()
    groups = sf["series_id"].to_numpy()
    tr, te = np.where(~ho)[0], np.where(ho)[0]
    scale, grid = policy.choose_team_scale(x[tr], y[tr], [teams[i] for i in tr], groups[tr])
    team_pol = policy.fit_policy(x[tr], y[tr], [teams[i] for i in tr], True, scale)
    league_pol = policy.fit_policy(x[tr], y[tr], [teams[i] for i in tr], False)
    p_team = team_pol.predict(x[te], [teams[i] for i in te])
    p_league = league_pol.predict(x[te], [teams[i] for i in te])
    ll_team = policy.multiclass_log_loss(y[te], p_team)
    ll_league = policy.multiclass_log_loss(y[te], p_league)
    onehot = np.eye(len(actions.ACTIONS))[y[te]]
    ece, reliability = metrics.ece_and_reliability(onehot.ravel(), p_team.ravel())
    winner = "team" if ll_team < ll_league else "league"
    served = policy.fit_policy(x, y, teams, winner == "team", scale)
    _save(served, out / "m7.pkl")
    policy.dirichlet_table(sf, labels["primary"]).write_parquet(out / "m7_dirichlet.parquet")
    return {
        "holdout_log_loss_team": round(ll_team, 5),
        "holdout_log_loss_league": round(ll_league, 5),
        "served": winner,
        "team_scale": scale,
        "cv": grid,
        "ece_one_vs_rest": round(ece, 4),
        "reliability": reliability,
    }


def _spikes(s: Silver, sf: pl.DataFrame, wp: np.ndarray, out: Path) -> dict[str, Any]:
    p = players(s).select("game_id", "player_id", "team_id", "champion", "role")
    lvl6 = (
        s.frames.filter(pl.col("level") >= 6)
        .group_by("game_id", "player_id")
        .agg(pl.col("t").min().alias("clock_s"))
        .with_columns(spike=pl.lit("level_6"))
    )
    items = (
        completed_buys(s)
        .filter(pl.col("order") <= 2)
        .select("game_id", "player_id", "clock_s", pl.format("item_{}", "order").alias("spike"))
    )
    events = pl.concat([lvl6.select(items.columns), items]).join(p, on=["game_id", "player_id"])
    bumps = spikes.spike_bumps(events, sf, wp)
    bumps.write_parquet(out / "spike_bumps.parquet")
    return {
        "rows": bumps.height,
        "median_bump": {
            r["spike"]: round(r["wp_bump"], 4)
            for r in bumps.group_by("spike").agg(pl.col("wp_bump").median()).to_dicts()
        },
    }


def refresh_triggers(var_dir: Path) -> int:
    """Rebuild only the M4 trigger tables from saved labels (D-149), without refitting models.
    Uses the same state frame and kill zones as `train_all`. Returns the number of trigger rows."""
    out = var_dir / "models"
    s = load_silver(var_dir)
    sf = _states(s)
    saved = pl.read_parquet(out / "m4_labels.parquet")
    if saved.height != sf.height:
        raise ValueError("m4_labels.parquet does not match the state frame; run `train`")
    labels = saved.drop("wp", "dwp", "series_id")
    kills = zone_of_kill(s).with_columns(
        lane=pl.col("zone").replace_strict(LANE_OF_ZONE, default=None)
    )
    rows = actions.trigger_rows(
        sf, labels, saved["dwp"].to_numpy(), s.objectives, kills, saved["wp"].to_numpy()
    )
    actions.trigger_tables(rows).write_parquet(out / "m4_triggers.parquet")
    actions.trigger_team_tables(rows).write_parquet(out / "m4_trigger_teams.parquet")
    return rows.height


def train_all(var_dir: Path) -> dict[str, Any]:
    """Fit, evaluate and save every P5 model. Returns the metrics written to metrics.json."""
    start = time.monotonic()
    out = var_dir / "models"
    out.mkdir(parents=True, exist_ok=True)
    s = load_silver(var_dir)
    sf = _states(s)
    ho = features.is_holdout(sf)
    m1_all, offsets, r1 = _m1(sf, ho, out)
    r1["latency_ms"] = _timed_ms(lambda: m1_all.predict(features.matrix(sf.head(1))))
    report: dict[str, Any] = {"rows": sf.height, "holdout_rows": int(ho.sum()), "m1": r1}
    report["m2"] = _m2(s, out)
    wp, r34 = _m3_m4(s, sf, m1_all, out)
    report.update(r34)
    report["m5"] = _m5(sf, ho, offsets, r1["holdout"]["log_loss"], out)
    report["m7"] = _m7(s, sf, ho, out)
    report["spikes"] = _spikes(s, sf, wp, out)
    report["seconds"] = round(time.monotonic() - start, 1)
    (out / "metrics.json").write_text(json.dumps(report, indent=1), encoding="utf-8")
    return report
