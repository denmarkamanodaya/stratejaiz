"""FastAPI app (P7): thin handlers that validate input, call one advice function and shape it.

Handlers are sync, so FastAPI runs the CPU-bound advice in its threadpool. Errors use one
envelope: {"error": {"code", "message"}}. With DEMO_AUTH on, every route except /healthz and the
login page needs the signed session cookie (D-42).
"""

from __future__ import annotations

import time
from pathlib import Path
from typing import Any, Literal

from fastapi import FastAPI, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import (
    HTMLResponse,
    JSONResponse,
    PlainTextResponse,
    RedirectResponse,
    Response,
)
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from stratejaiz import settings as settings_mod
from stratejaiz.advise import ask as ask_mod
from stratejaiz.advise import (
    champions,
    draft_analysis,
    items,
    lab,
    lanes,
    orgs,
    planning,
    scout,
    team_champions,
    usage,
)
from stratejaiz.advise.bench import player_duels
from stratejaiz.advise.changes import what_changed
from stratejaiz.advise.context import ROLES, AdviceError, Context
from stratejaiz.advise.draft_coach import draft_coach
from stratejaiz.advise.draft_shift import draft_shift
from stratejaiz.advise.draft_story import draft_story
from stratejaiz.advise.dragons import dragons_report
from stratejaiz.advise.fights import fights_report
from stratejaiz.advise.game_plan import game_plan
from stratejaiz.advise.insights import insights
from stratejaiz.advise.match import check_match_inputs, match_prep
from stratejaiz.advise.scorecard import scorecard
from stratejaiz.advise.story_frames import story_frames
from stratejaiz.advise.timeline import timeline_frames
from stratejaiz.advise.vision import vision_report
from stratejaiz.advise.win_paths import win_paths
from stratejaiz.api import auth, exports
from stratejaiz.api.schemas import (
    AskOut,
    AskRequest,
    BuildsOut,
    BuildsRequest,
    ChampionLabOut,
    ChampionStatsOut,
    ChampionTeamsOut,
    ChangesOut,
    CoachOut,
    CoachRequest,
    CounterRequest,
    CounterRow,
    DecisionOut,
    DecisionRequest,
    DraftBoardOut,
    DraftRequest,
    DraftScoreOut,
    DraftScoreRequest,
    DraftShiftOut,
    DraftStoryOut,
    DraftStoryRequest,
    DragonsOut,
    DuelsOut,
    DuelsRequest,
    FightsOut,
    GamePlanOut,
    GamePlanRequest,
    InsightsOut,
    InsightsRequest,
    ItemClockRequest,
    LineupOut,
    MatchPrepOut,
    MatchRequest,
    MatchupDetailOut,
    MetaOut,
    OrgOut,
    PlanTimelineRequest,
    PlaybookOut,
    PreviewOut,
    PreviewRequest,
    ScorecardOut,
    ScoutRequest,
    SettingsIO,
    SettingsOut,
    Side,
    StateRequest,
    StoryFramesOut,
    StrongIntoRequest,
    TimelineOut,
    TimelineRequest,
    VisionOut,
    WinPathsOut,
)
from stratejaiz.config import Config
from stratejaiz.model.zones import MAP_GEOMETRY, ZONES

OPEN_PATHS = {"/healthz", "/login", "/v1/login"}
FAILED_LOGIN_DELAY_S = 3.0  # slows guessing: the judges' password is short
LOGIN_PAGE = """<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>stratejaiz</title>
<style>body{font-family:system-ui,sans-serif;background:#f6f7f9;display:grid;place-items:center;
height:100vh;margin:0}form{background:#fff;padding:2rem;border-radius:12px;box-shadow:0 2px 12px
#0001;display:grid;gap:.75rem;width:min(320px,90vw)}button{padding:.6rem;border:0;border-radius:8px;
background:#1f4fd8;color:#fff;font-weight:600}p{color:#b42318;min-height:1.2em;margin:0}</style>
</head><body><form id="f"><strong>stratejaiz demo</strong>
<label>Password <input type="password" id="pw" autocomplete="current-password" required></label>
<button>Enter</button><p id="msg"></p></form><script>
document.getElementById('f').onsubmit=async e=>{e.preventDefault();
const r=await fetch('/v1/login',{method:'POST',headers:{'Content-Type':'application/json'},
body:JSON.stringify({password:document.getElementById('pw').value})});
if(r.ok){location.href='/'}else{document.getElementById('msg').textContent='Wrong password'}};
</script></body></html>"""


class LoginRequest(BaseModel):
    password: str = Field(min_length=1, max_length=200)


def _error(status: int, code: str, message: str) -> JSONResponse:
    return JSONResponse(status_code=status, content={"error": {"code": code, "message": message}})


def _picks(model: Any) -> list[dict[str, Any]]:
    return [p.model_dump() for p in model]


def _parse_comp(text: str) -> list[dict[str, str]]:
    """'top:K'Sante,jungle:Vi,...' -> picks (export query strings)."""
    picks = []
    for part in text.split(","):
        role, _, champion = part.partition(":")
        picks.append({"role": role.strip(), "champion": champion.strip()})
    return picks


def _is_https(request: Request) -> bool:
    """HTTPS as the client saw it: Lambda Function URLs terminate TLS and set X-Forwarded-Proto.

    The cookie is `Secure` on HTTPS only, so the gate also works on plain-HTTP localhost.
    """
    return request.headers.get("x-forwarded-proto", request.url.scheme) == "https"


def _check(ctx: Context, body: MatchRequest) -> None:
    check_match_inputs(
        ctx,
        body.our_team,
        body.their_team,
        _picks(body.ours),
        _picks(body.theirs),
        body.series_picks,
    )


def create_app(
    ctx: Context, config: Config, web_dist: Path | None = None, image_dir: Path | None = None
) -> FastAPI:
    """Build the app around one loaded context."""
    app = FastAPI(
        title="stratejaiz",
        version="0.1.0",
        description="League of Legends scouting and game-plan engine (coaching tool).",
    )

    @app.exception_handler(AdviceError)
    def _advice_error(_: Request, exc: AdviceError) -> JSONResponse:
        return _error(422, exc.code, str(exc))

    @app.exception_handler(RequestValidationError)
    def _validation_error(_: Request, exc: RequestValidationError) -> JSONResponse:
        first = exc.errors()[0] if exc.errors() else {}
        where = ".".join(str(p) for p in first.get("loc", []))
        return _error(422, "BAD_REQUEST", f"{where}: {first.get('msg', 'invalid request')}")

    @app.middleware("http")
    async def _no_stale_html(request: Request, call_next: Any) -> Response:
        # The SPA's index.html names hashed asset files; a cached copy keeps serving an old build.
        response = await call_next(request)
        if response.headers.get("content-type", "").startswith("text/html"):
            response.headers["Cache-Control"] = "no-cache"
        return response

    @app.middleware("http")
    async def _gate(request: Request, call_next: Any) -> Response:
        if not config.demo_auth or request.url.path in OPEN_PATHS:
            return await call_next(request)
        if auth.valid_session(request.cookies.get(auth.COOKIE), config.session_secret or ""):
            return await call_next(request)
        if request.url.path.startswith("/v1/"):
            return _error(401, "UNAUTHORIZED", "log in first")
        return RedirectResponse("/login", status_code=303)

    @app.get("/healthz", include_in_schema=False)
    def healthz() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/login", include_in_schema=False, response_class=HTMLResponse)
    def login_page() -> str:
        return LOGIN_PAGE

    @app.post("/v1/login", include_in_schema=False)
    def login(body: LoginRequest, request: Request) -> Response:
        if not config.demo_auth:
            return JSONResponse({"status": "auth off"})
        if not auth.verify_password(body.password, config.demo_password_hash or ""):
            time.sleep(FAILED_LOGIN_DELAY_S)
            return _error(401, "UNAUTHORIZED", "wrong password")
        response = JSONResponse({"status": "ok"})
        response.set_cookie(
            auth.COOKIE,
            auth.make_session(config.session_secret or ""),
            max_age=auth.SESSION_S,
            httponly=True,
            secure=_is_https(request),
            samesite="lax",
        )
        return response

    @app.get("/v1/meta", response_model=MetaOut)
    def meta() -> dict[str, Any]:
        base = ctx.table("champ_role_baseline")
        champions = {
            role: base.filter(base["role"] == role, base["n"] >= 3)
            .sort("n", descending=True)["champion"]
            .to_list()
            for role in ROLES
        }
        rosters: dict[str, dict[str, Any]] = {}
        for r in ctx.table("rosters").to_dicts():
            rosters.setdefault(r["team_id"], {})[r["role"]] = {
                "player_id": r["player_id"],
                "name": r["player_name"],
            }
        items_static = ctx.engine.static_items
        completed = sorted(
            items_static.filter(items_static["class"] == "completed")["name"].to_list()
        )
        return {
            "teams": ctx.table("teams").to_dicts(),
            "rosters": rosters,
            "champions": champions,
            "roles": list(ROLES),
            "items": completed,
            "zones": list(ZONES),
            "map": MAP_GEOMETRY,
            "ddragon_version": str(items_static["ddragon_version"][0])
            if items_static.height
            else "",
            **_image_maps(ctx),
        }

    @app.get("/v1/champions", response_model=ChampionStatsOut)
    def champion_stats(patch: str | None = Query(None, max_length=10)) -> dict[str, Any]:
        return champions.champion_stats(ctx, patch)

    @app.get("/v1/champions/{champion}/teams", response_model=ChampionTeamsOut)
    def champion_teams(
        champion: str, patch: str | None = Query(None, max_length=10)
    ) -> dict[str, Any]:
        return team_champions.teams_on_champion(ctx, champion, patch)

    @app.get("/v1/champions/{champion}/lab", response_model=ChampionLabOut)
    def champion_lab(
        champion: str,
        role: str = Query(..., max_length=20),
        vs: str | None = Query(None, max_length=40),
    ) -> dict[str, Any]:
        return lab.champion_lab(ctx, champion, role, vs)

    @app.post("/v1/champions/builds", response_model=BuildsOut)
    def champion_builds(body: BuildsRequest) -> dict[str, Any]:
        return {"builds": lab.pick_builds(ctx, [p.model_dump() for p in body.picks])}

    def _settings_out() -> dict[str, Any]:
        return {
            "current": ctx.settings.model_dump(),
            "defaults": settings_mod.defaults().model_dump(),
            "read_only": config.demo_auth or ctx.var_dir is None,
        }

    @app.get("/v1/settings", response_model=SettingsOut)
    def get_settings() -> dict[str, Any]:
        return _settings_out()

    def _merged(body: SettingsIO) -> settings_mod.Settings:
        """Request values over the current settings (a missing section keeps its current value)."""
        data = ctx.settings.model_dump()
        data.update({k: v for k, v in body.model_dump().items() if v is not None})
        return settings_mod.Settings.model_validate(data)

    def _store(new: settings_mod.Settings) -> Response | dict[str, Any]:
        # The hosted demo (auth on, read-only filesystem) keeps the defaults for every judge.
        if config.demo_auth or ctx.var_dir is None:
            return _error(403, "SETTINGS_READ_ONLY", "settings can't be changed on the hosted demo")
        settings_mod.save_settings(ctx.var_dir, new)
        ctx.settings = new
        ctx.cache.clear()
        return _settings_out()

    @app.put("/v1/settings", response_model=SettingsOut)
    def put_settings(body: SettingsIO) -> Any:
        if config.demo_auth or ctx.var_dir is None:  # checked before reading current values
            return _error(403, "SETTINGS_READ_ONLY", "settings can't be changed on the hosted demo")
        return _store(_merged(body))

    @app.post("/v1/settings/reset", response_model=SettingsOut)
    def reset_settings() -> Any:
        return _store(settings_mod.defaults())

    @app.post("/v1/settings/preview", response_model=PreviewOut)
    def preview_settings(body: PreviewRequest) -> dict[str, Any]:
        orgs._check(ctx, body.team, body.patch)
        proposed = settings_mod.UsageSettings.model_validate(body.settings.usage.model_dump())
        return {
            "team": ctx.team_names[body.team],
            "patch": body.patch,
            "roles": usage.top_by_role(ctx, body.team, body.patch, 3, proposed),
        }

    @app.get("/v1/draft/lineup", response_model=LineupOut)
    def draft_lineup(
        team: str = Query(..., max_length=20),
        patch: str | None = Query(None, max_length=10),
        exclude: str = Query("", max_length=2000),
        rank: Literal["usage", "played"] = Query("usage"),
    ) -> dict[str, Any]:
        orgs._check(ctx, team, patch)
        blocked = {c.strip() for c in exclude.split(",") if c.strip()}
        pick = usage.most_played_lineup if rank == "played" else usage.likely_lineup
        return {
            "team_id": team,
            "team": ctx.team_names[team],
            "patch": patch,
            "rows": pick(ctx, team, patch, blocked),
        }

    @app.get("/v1/draft/playbook", response_model=PlaybookOut)
    def draft_playbook(
        team: str = Query(..., max_length=20), patch: str | None = Query(None, max_length=10)
    ) -> dict[str, Any]:
        return draft_analysis.playbook(ctx, team, patch)

    @app.post("/v1/draft/score", response_model=DraftScoreOut)
    def draft_score(body: DraftScoreRequest) -> dict[str, Any]:
        return draft_analysis.draft_score(
            ctx,
            body.our_team,
            body.their_team,
            body.side,
            [p.model_dump() for p in body.ours],
            [p.model_dump() for p in body.theirs],
            body.series_picks,
            body.patch,
            _merged(body.settings) if body.settings else None,
        )

    @app.get("/v1/orgs/{team_id}", response_model=OrgOut)
    def org(team_id: str, patch: str | None = Query(None, max_length=10)) -> dict[str, Any]:
        return orgs.org_report(ctx, team_id, patch)

    @app.get("/v1/orgs/{team_id}/h2h/{opp_id}", response_model=MatchupDetailOut)
    def org_matchup(
        team_id: str, opp_id: str, patch: str | None = Query(None, max_length=10)
    ) -> dict[str, Any]:
        return orgs.matchup_detail(ctx, team_id, opp_id, patch)

    @app.post("/v1/match/prep", response_model=MatchPrepOut)
    def prep(body: MatchRequest) -> dict[str, Any]:
        return match_prep(
            ctx,
            body.our_team,
            body.their_team,
            _picks(body.ours),
            _picks(body.theirs),
            body.side,
            body.game_number,
            body.series_picks,
        )

    @app.post("/v1/match/plan", response_model=GamePlanOut)
    def match_plan(body: GamePlanRequest) -> dict[str, Any]:
        return game_plan(
            ctx,
            body.our_team,
            body.their_team,
            _picks(body.ours),
            _picks(body.theirs),
            body.side,
            body.game_number,
            body.series_picks,
            body.scenario,
        )

    @app.post("/v1/match/win-paths", response_model=WinPathsOut)
    def match_win_paths(body: MatchRequest) -> dict[str, Any]:
        _check(ctx, body)
        return win_paths(ctx, body.our_team, body.their_team, body.side)

    @app.get("/v1/teams/{team_id}/changes", response_model=ChangesOut)
    def team_changes(team_id: str) -> dict[str, Any]:
        return what_changed(ctx, team_id)

    @app.post("/v1/match/story-frames", response_model=StoryFramesOut)
    def match_story_frames(body: MatchRequest) -> dict[str, Any]:
        _check(ctx, body)
        return story_frames(ctx, _picks(body.ours), _picks(body.theirs), body.side)

    @app.post("/v1/match/timeline", response_model=TimelineOut)
    def timeline(body: TimelineRequest) -> dict[str, Any]:
        _check(ctx, body)
        return timeline_frames(
            ctx,
            body.our_team,
            body.their_team,
            _picks(body.ours),
            _picks(body.theirs),
            body.side,
            body.override_t,
            body.overrides or None,
        )

    @app.post("/v1/match/decision", response_model=DecisionOut)
    def decision(body: DecisionRequest) -> dict[str, Any]:
        _check(ctx, body)
        overrides = (
            body.overrides if body.override_t is not None and body.t >= body.override_t else None
        )
        return planning.options_at(
            ctx, body.our_team, body.their_team, body.side, body.t, overrides
        )

    @app.post("/v1/counter", response_model=list[CounterRow])
    def counter(body: CounterRequest) -> list[dict[str, Any]]:
        ctx.check_champion(body.enemy)
        return lanes.counter_picks(ctx, body.role, body.enemy, body.locked, body.pool, body.side)

    @app.post("/v1/insights", response_model=InsightsOut)
    def match_insights(body: InsightsRequest) -> dict[str, Any]:
        ours, theirs = _picks(body.ours), _picks(body.theirs)
        plan = None
        if body.scope == "plan":
            plan = game_plan(
                ctx,
                body.our_team,
                body.their_team,
                ours,
                theirs,
                body.side,
                body.game_number,
                body.series_picks,
            )
        return insights(
            ctx, body.our_team, body.their_team, (ours, theirs), body.side, body.scope, plan
        )

    @app.post("/v1/match/players", response_model=DuelsOut)
    def match_players(body: DuelsRequest) -> dict[str, Any]:
        return player_duels(
            ctx, body.our_team, body.their_team, _picks(body.ours), _picks(body.theirs), body.scope
        )

    @app.get("/v1/fights/{team_id}", response_model=FightsOut)
    def fights(team_id: str, side: Side = "blue") -> dict[str, Any]:
        return fights_report(ctx, team_id, side)

    @app.get("/v1/dragons/{team_id}", response_model=DragonsOut)
    def dragons(team_id: str, side: Side = "blue") -> dict[str, Any]:
        return dragons_report(ctx, team_id, side)

    @app.get("/v1/vision/{team_id}", response_model=VisionOut)
    def vision(team_id: str, side: Side = "blue") -> dict[str, Any]:
        return vision_report(ctx, team_id, side)

    @app.post("/v1/counter/into", response_model=list[CounterRow])
    def counter_into(body: StrongIntoRequest) -> list[dict[str, Any]]:
        ctx.check_champion(body.champion)
        return lanes.strong_into(ctx, body.role, body.champion, body.side)

    @app.post("/v1/items/clock")
    def item_clock(body: ItemClockRequest) -> dict[str, Any]:
        ctx.check_champion(body.champion)
        return items.item_clock(
            ctx, body.champion, body.role, body.enemy, body.clock_s, body.gold, body.owned
        )

    @app.post("/v1/plan/timeline")
    def plan_timeline(body: PlanTimelineRequest) -> dict[str, Any]:
        ctx.check_team(body.our_team)
        ctx.check_team(body.their_team)
        return planning.game_plan_timeline(
            ctx, body.our_team, body.their_team, _picks(body.ours), body.side
        )

    @app.post("/v1/state/advise")
    def state_advise(body: StateRequest) -> dict[str, Any]:
        ctx.check_team(body.our_team)
        ctx.check_team(body.their_team)
        return planning.state_advice(
            ctx, body.our_team, body.their_team, body.side, body.t, body.overrides
        )

    @app.post("/v1/scout")
    def scout_route(body: ScoutRequest) -> dict[str, Any]:
        return scout.scout_report(ctx, body.team)

    @app.post("/v1/draft/coach", response_model=CoachOut)
    def draft_coach_route(body: CoachRequest) -> dict[str, Any]:
        return draft_coach(
            ctx,
            body.our_team,
            body.their_team,
            body.side,
            [p.model_dump() for p in body.sequence],
            body.series_picks,
            body.patch,
            body.first_pick,
        )

    @app.get("/v1/teams/{team_id}/scorecard", response_model=ScorecardOut)
    def team_scorecard(team_id: str) -> dict[str, Any]:
        return scorecard(ctx, team_id)

    @app.post("/v1/draft/story", response_model=DraftStoryOut)
    def draft_story_route(body: DraftStoryRequest) -> dict[str, Any]:
        return draft_story(
            ctx,
            body.our_team,
            body.their_team,
            body.side,
            (_picks(body.ours), _picks(body.theirs), body.bans),
            body.series_picks,
            body.patch,
        )

    @app.post("/v1/ask", response_model=AskOut)
    def ask_route(body: AskRequest) -> dict[str, Any]:
        # Read-only; the question text is never logged (PQ privacy rule).
        return ask_mod.ask(ctx, body.question, body.context.model_dump())

    @app.get("/v1/draft/shift/{team_id}", response_model=DraftShiftOut)
    def draft_shift_route(team_id: str) -> dict[str, Any]:
        return draft_shift(ctx, team_id)

    @app.post("/v1/draft/board", response_model=DraftBoardOut)
    def draft_board(body: DraftRequest) -> dict[str, Any]:
        current = body.current.model_dump() if body.current else None
        for name in (current or {}).get("bans", []):
            ctx.check_champion(name)
        return scout.draft_board(
            ctx,
            body.our_team,
            body.their_team,
            body.series_picks,
            body.game_number,
            current,
            body.pick_role,
            body.side,
        )

    @app.get("/v1/export/prep.{fmt}")
    def export_prep(
        fmt: str,
        our_team: str,
        their_team: str,
        ours: str,
        theirs: str,
        side: Side = "blue",
        game_number: int = Query(1, ge=1, le=5),
        locked: str = Query("", max_length=2000),
    ) -> Response:
        series = [[c.strip() for c in locked.split(",") if c.strip()]] if locked else []
        report = match_prep(
            ctx,
            our_team,
            their_team,
            _parse_comp(ours),
            _parse_comp(theirs),
            side,
            game_number,
            series,
        )
        if fmt == "md":
            return PlainTextResponse(exports.prep_markdown(report), media_type="text/markdown")
        if fmt == "csv":
            return PlainTextResponse(exports.rows_csv(report["lanes"]), media_type="text/csv")
        return _error(404, "NOT_FOUND", "use .md or .csv")

    @app.get("/v1/export/scout.{fmt}")
    def export_scout(fmt: str, team: str) -> Response:
        report = scout.scout_report(ctx, team)
        if fmt == "md":
            return PlainTextResponse(exports.scout_markdown(report), media_type="text/markdown")
        if fmt == "csv":
            rows = [{"phase": ph, **r} for ph, rs in report["draft_priority"].items() for r in rs]
            return PlainTextResponse(exports.rows_csv(rows), media_type="text/csv")
        return _error(404, "NOT_FOUND", "use .md or .csv")

    @app.get("/v1/export/draft.{fmt}")
    def export_draft(
        fmt: str, our_team: str, their_team: str, game_number: int = 1, locked: str = ""
    ) -> Response:
        picks = [[c for c in locked.split(",") if c]] if locked else []
        board = scout.draft_board(ctx, our_team, their_team, picks, game_number)
        if fmt == "md":
            return PlainTextResponse(exports.draft_markdown(board), media_type="text/markdown")
        if fmt == "csv":
            rows = [
                {"role": role, **c}
                for role, pool in board["their_pools"].items()
                for c in pool["comfort"]
            ]
            return PlainTextResponse(exports.rows_csv(rows), media_type="text/csv")
        return _error(404, "NOT_FOUND", "use .md or .csv")

    if image_dir and image_dir.is_dir():
        # Data Dragon icons and the minimap from the local cache (Riot assets, D-44), gated
        # like every other route when auth is on.
        app.mount("/dd", StaticFiles(directory=image_dir), name="ddragon")
    if web_dist and (web_dist / "index.html").exists():
        app.mount("/", StaticFiles(directory=web_dist, html=True), name="spa")
    return app


def _image_maps(ctx: Context) -> dict[str, Any]:
    """Champion and item image file names for the web client (served under /dd/)."""
    champs = ctx.engine.static_champions
    items = ctx.engine.static_items
    has_r = "r_image" in champs.columns
    champion_images = {
        r["name"]: {"square": r["image"], "ultimate": r["r_image"] if has_r else None}
        for r in champs.select("name", "image", *(["r_image"] if has_r else [])).to_dicts()
    }
    item_images = dict(zip(items["name"], items["image"], strict=True)) if items.height else {}
    return {
        "champion_images": champion_images,
        "item_images": item_images,
        "minimap": "map/map11.png",
    }
