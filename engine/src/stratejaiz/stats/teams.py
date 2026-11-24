"""Team tables: team_tendencies, team_identity, head_to_head (P4). Pure."""

from __future__ import annotations

import polars as pl

from stratejaiz.stats.core import hist_quantiles, low_data, to_bin, weighted
from stratejaiz.stats.inputs import Silver, players

LEAD_GOLD = 2000
EARLY_S = 600
DIFF_TICKS = (600, 900, 1200, 1500)
CLOCK_BIN = 30
FIRST_EPIC_CHOICES = ("dragon", "void_grub", "herald")
# Raw games led / trailed by 2k gold at 15:00 and their wins: the true n behind lead_conversion
# and comeback_rate (all games is the wrong denominator for those rates).
LEAD_COUNTS = ("lead15_games", "lead15_wins", "behind15_games", "behind15_wins")


def _team_games(s: Silver) -> pl.DataFrame:
    g = s.games.filter(pl.col("patch").is_not_null())
    sides = []
    for side, other in (("blue", "red"), ("red", "blue")):
        sides.append(
            g.select(
                "game_id",
                "patch",
                "series_id",
                "game_number",
                pl.col(f"{side}_team_id").alias("team_id"),
                pl.col(f"{other}_team_id").alias("opp_id"),
                pl.lit(side).alias("side"),
                (pl.col("winner_team_id") == pl.col(f"{side}_team_id")).alias("won"),
            )
        )
    return pl.concat(sides)


def _gold_diffs(s: Silver) -> pl.DataFrame:
    tf = s.team_frames.filter(pl.col("t").is_in(DIFF_TICKS)).select(
        "game_id", "team_id", "t", "gold"
    )
    opp = tf.rename({"team_id": "opp_id", "gold": "opp_gold"})
    tg = _team_games(s).select("game_id", "team_id", "opp_id")
    d = tf.join(tg, on=["game_id", "team_id"]).join(opp, on=["game_id", "opp_id", "t"])
    return (
        d.with_columns(gd=pl.col("gold") - pl.col("opp_gold"))
        .pivot(on="t", index=["game_id", "team_id"], values="gd")
        .rename({str(t): f"gd{t // 60}" for t in DIFF_TICKS})
    )


def _blind_picks(s: Silver) -> pl.DataFrame:
    """Per team-game: picks made before the enemy's same-role pick (blind) and total picks."""
    order = (
        s.series_draft.select("game_id", "picks")
        .explode("picks")
        .with_columns(pick_no=pl.int_range(pl.len()).over("game_id"))
        .rename({"picks": "champion"})
    )
    p = players(s).select("game_id", "team_id", "champion", "role")
    o = order.join(p, on=["game_id", "champion"])
    enemy = o.select(
        "game_id", "role", pl.col("team_id").alias("e_team"), pl.col("pick_no").alias("e_no")
    )
    both = o.join(enemy, on=["game_id", "role"]).filter(pl.col("team_id") != pl.col("e_team"))
    return both.group_by("game_id", "team_id").agg(
        (pl.col("pick_no") < pl.col("e_no")).sum().alias("blind_picks"), pl.len().alias("picks")
    )


def team_suff(s: Silver) -> dict[str, pl.DataFrame]:
    """Per team x patch counts behind team_tendencies and team_identity.

    Gold diffs stay null for games that ended before that minute, so they are left out of the
    mean and of `n_gd*` (filling them with 0 pulled short stomps toward even).
    """
    tg = _team_games(s)
    gd_cols = [f"gd{t // 60}" for t in DIFF_TICKS]
    kills = (
        s.kills.filter(pl.col("clock_s") < EARLY_S)
        .group_by("game_id", pl.col("killer_team_id").alias("team_id"))
        .len("early_kills")
    )
    obj = s.objectives.filter(pl.col("team_id").is_not_null())
    first_epic = (
        obj.filter(pl.col("objective").is_in(FIRST_EPIC_CHOICES))
        .sort("clock_s")
        .group_by("game_id", "team_id")
        .first()
        .select("game_id", "team_id", pl.col("objective").alias("first_epic"))
    )
    taken = obj.group_by("game_id", "team_id").agg(
        (pl.col("objective") == o).sum().alias(f"{o}s_taken")
        for o in ("void_grub", "dragon", "plate")
    )
    totals = obj.group_by("game_id").agg(
        (pl.col("objective") == o).sum().alias(f"{o}s_total") for o in ("void_grub", "dragon")
    )
    rows = (
        tg.join(kills, on=["game_id", "team_id"], how="left")
        .join(_gold_diffs(s), on=["game_id", "team_id"], how="left")
        .join(first_epic, on=["game_id", "team_id"], how="left")
        .join(taken, on=["game_id", "team_id"], how="left")
        .join(totals, on="game_id", how="left")
        .join(_blind_picks(s), on=["game_id", "team_id"], how="left")
        .with_columns(pl.col(pl.Int64, pl.UInt32).exclude(gd_cols).fill_null(0))
    )
    summary = rows.group_by("patch", "team_id").agg(
        pl.len().alias("games"),
        pl.col("won").sum().alias("wins"),
        (pl.col("side") == "blue").sum().alias("blue_games"),
        (pl.col("won") & (pl.col("side") == "blue")).sum().alias("blue_wins"),
        pl.col("early_kills").sum(),
        *(pl.col(c).is_not_null().sum().alias(f"n_{c}") for c in gd_cols),
        *(pl.col(c).sum().alias(f"{c}_sum") for c in gd_cols),
        (pl.col("gd15") >= LEAD_GOLD).sum().alias("lead15_games"),
        ((pl.col("gd15") >= LEAD_GOLD) & pl.col("won")).sum().alias("lead15_wins"),
        (pl.col("gd15") <= -LEAD_GOLD).sum().alias("behind15_games"),
        ((pl.col("gd15") <= -LEAD_GOLD) & pl.col("won")).sum().alias("behind15_wins"),
        *((pl.col("first_epic") == o).sum().alias(f"first_epic_{o}") for o in FIRST_EPIC_CHOICES),
        pl.col("void_grubs_taken").sum(),
        pl.col("void_grubs_total").sum(),
        pl.col("dragons_taken").sum(),
        pl.col("dragons_total").sum(),
        pl.col("plates_taken").sum(),
        pl.col("blind_picks").sum(),
        pl.col("picks").sum(),
    )
    firsts = (
        obj.filter(pl.col("objective").is_in(["tower", "baron"]))
        .sort("clock_s")
        .group_by("game_id", "team_id", "objective")
        .first()
        .join(tg.select("game_id", "team_id", "patch"), on=["game_id", "team_id"])
    )
    p = players(s)
    return {
        "team_summary": summary,
        "team_first_hist": firsts.group_by(
            "patch", "team_id", "objective", to_bin(pl.col("clock_s"), CLOCK_BIN).alias("bin")
        ).len("n"),
        "team_champ_roles": p.group_by("patch", "team_id", "champion", "role").len("n"),
    }


def _rates(w: pl.DataFrame) -> pl.DataFrame:
    def ratio(a: str, b: str) -> pl.Expr:
        return pl.when(pl.col(f"{b}_eff") > 0).then(pl.col(f"{a}_eff") / pl.col(f"{b}_eff"))

    return w.with_columns(
        wr=ratio("wins", "games"),
        blue_wr=ratio("blue_wins", "blue_games"),
        red_wr=pl.when((pl.col("games_eff") - pl.col("blue_games_eff")) > 0).then(
            (pl.col("wins_eff") - pl.col("blue_wins_eff"))
            / (pl.col("games_eff") - pl.col("blue_games_eff"))
        ),
        early_kills_per_game=ratio("early_kills", "games"),
        lead_conversion=ratio("lead15_wins", "lead15_games"),
        comeback_rate=ratio("behind15_wins", "behind15_games"),
        first_epic_dragon_share=ratio("first_epic_dragon", "games"),
        first_epic_grub_share=ratio("first_epic_void_grub", "games"),
        grub_share=ratio("void_grubs_taken", "void_grubs_total"),
        dragon_share=ratio("dragons_taken", "dragons_total"),
        blind_pick_share=ratio("blind_picks", "picks"),
        low_data=low_data(pl.col("games")),
    )


def team_tendencies_final(suff: dict[str, pl.DataFrame], weights: pl.DataFrame) -> pl.DataFrame:
    """Side WR, first-objective preference, early aggression, lead conversion."""
    w = _rates(weighted(suff["team_summary"], weights, ["team_id"]))
    return w.select(
        "team_id",
        pl.col("games").alias("n"),
        pl.col("games_eff").alias("n_eff"),
        "wr",
        "blue_wr",
        "red_wr",
        "first_epic_dragon_share",
        "first_epic_grub_share",
        "early_kills_per_game",
        "lead_conversion",
        "comeback_rate",
        *LEAD_COUNTS,
        "low_data",
    ).sort("team_id")


def team_identity_final(
    suff: dict[str, pl.DataFrame], weights: pl.DataFrame, ref_patch: str
) -> pl.DataFrame:
    """Gold-diff curve, lead conversion/comebacks, objective priority, tempo, flex picks.

    Plates per game use only the reference patch's season (counts differ by season, D-67).
    """
    w = _rates(weighted(suff["team_summary"], weights, ["team_id"]))
    curve = [
        (pl.col(f"gd{t // 60}_sum_eff") / pl.col(f"n_gd{t // 60}_eff")).alias(f"gd{t // 60}")
        for t in DIFF_TICKS
    ]
    season = ref_patch.split(".")[0]
    in_season = weights.filter(pl.col("patch").str.starts_with(f"{season}."))
    plates = weighted(suff["team_summary"], in_season, ["team_id"]).select(
        "team_id",
        (pl.col("plates_taken_eff") / pl.col("games_eff")).alias("plates_per_game_season"),
    )
    hist = weighted(suff["team_first_hist"], weights, ["team_id", "objective", "bin"])
    q = (
        hist_quantiles(hist, ["team_id", "objective"], CLOCK_BIN, (0.5,))
        .pivot(on="objective", index="team_id", values="p50")
        .rename({"tower": "first_tower_p50", "baron": "first_baron_p50"}, strict=False)
    )
    roles = weighted(suff["team_champ_roles"], weights, ["team_id", "champion", "role"])
    flex = (
        roles.group_by("team_id", "champion")
        .agg(pl.col("role").n_unique().alias("k"))
        .filter(pl.col("k") >= 2)
        .group_by("team_id")
        .agg(pl.col("champion").sort().alias("flex_picks"))
    )
    return (
        w.with_columns(curve)
        .join(plates, on="team_id", how="left")
        .join(q, on="team_id", how="left")
        .join(flex, on="team_id", how="left")
        .select(
            "team_id",
            pl.col("games").alias("n"),
            pl.col("games_eff").alias("n_eff"),
            *[f"gd{t // 60}" for t in DIFF_TICKS],
            "lead_conversion",
            "comeback_rate",
            *LEAD_COUNTS,
            "grub_share",
            "dragon_share",
            "first_epic_grub_share",
            "first_epic_dragon_share",
            "plates_per_game_season",
            pl.col("^first_(tower|baron)_p50$"),
            "blue_wr",
            "red_wr",
            "blind_pick_share",
            "flex_picks",
            "low_data",
        )
        .sort("team_id")
    )


def head_to_head_suff(s: Silver) -> dict[str, pl.DataFrame]:
    """Per ordered team pair: games, wins, first dragon/baron, picks and bans vs each other."""
    tg = _team_games(s)
    firsts = (
        s.objectives.filter(
            pl.col("objective").is_in(["dragon", "baron"]), pl.col("team_id").is_not_null()
        )
        .sort("clock_s")
        .group_by("game_id", "objective")
        .first()
        .pivot(on="objective", index="game_id", values="team_id")
    )
    rows = tg.join(firsts, on="game_id", how="left")
    summary = rows.group_by("patch", "team_id", "opp_id").agg(
        pl.len().alias("games"),
        pl.col("won").sum().alias("wins"),
        (pl.col("dragon") == pl.col("team_id")).sum().alias("first_dragons"),
        (pl.col("baron") == pl.col("team_id")).sum().alias("first_barons"),
    )
    p = players(s).select("game_id", "team_id", "champion")
    picks = p.join(tg.select("game_id", "team_id", "opp_id", "patch"), on=["game_id", "team_id"])
    d = s.series_draft.select("game_id", "bans").explode("bans")
    return {
        "h2h_summary": summary,
        "h2h_picks": picks.group_by("patch", "team_id", "opp_id", "champion").len("n"),
        "h2h_game_bans": d.join(tg.select("game_id", "team_id", "opp_id", "patch"), on="game_id")
        .group_by("patch", "team_id", "opp_id", pl.col("bans").alias("champion"))
        .len("n"),
    }


def head_to_head_final(
    suff: dict[str, pl.DataFrame], weights: pl.DataFrame, top: int = 5
) -> pl.DataFrame:
    """Results and objective outcomes per pair (raw counts: head-to-head is all-time), with the
    most frequent picks and bans."""
    keys = ["team_id", "opp_id"]
    w = weighted(suff["h2h_summary"], weights, keys)

    def top_list(table: str, alias: str) -> pl.DataFrame:
        t = weighted(suff[table], weights, [*keys, "champion"]).sort("n", descending=True)
        return t.group_by(keys, maintain_order=True).agg(pl.col("champion").head(top).alias(alias))

    return (
        w.join(top_list("h2h_picks", "top_picks"), on=keys, how="left")
        .join(top_list("h2h_game_bans", "top_bans_in_games"), on=keys, how="left")
        .with_columns(
            wr=pl.col("wins") / pl.col("games"),
            first_dragon_rate=pl.col("first_dragons") / pl.col("games"),
            first_baron_rate=pl.col("first_barons") / pl.col("games"),
            low_data=low_data(pl.col("games")),
        )
        .select(
            *keys,
            pl.col("games").alias("n"),
            "wins",
            "wr",
            "first_dragon_rate",
            "first_baron_rate",
            "top_picks",
            "top_bans_in_games",
            "low_data",
        )
        .sort(*keys)
    )
