"""Request and response shapes: the one source for the API contract (P7).

`openapi-typescript` generates the web client's types from these (P8). Every guidance value that
comes from data carries `n` (and `low_data` when n < 10).
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from stratejaiz.settings import DraftSettings, DragonSettings, InsightSettings

Role = Literal["top", "jungle", "mid", "bot", "support"]
Side = Literal["blue", "red"]
Name = Field(min_length=1, max_length=40)


class Pick(BaseModel):
    """One champion in a comp."""

    model_config = ConfigDict(extra="forbid")
    role: Role
    champion: str = Name
    player_id: str | None = Field(default=None, max_length=20)


class MatchRequest(BaseModel):
    """Both teams and comps; the input of Match Prep, the timeline and decisions."""

    model_config = ConfigDict(extra="forbid")
    our_team: str = Field(min_length=1, max_length=20)
    their_team: str = Field(min_length=1, max_length=20)
    ours: list[Pick] = Field(min_length=5, max_length=5)
    theirs: list[Pick] = Field(min_length=5, max_length=5)
    side: Side = "blue"
    game_number: int = Field(default=1, ge=1, le=5)
    series_picks: list[list[str]] = Field(default_factory=list, max_length=4)


class TimelineRequest(MatchRequest):
    """Match inputs plus an optional state override from clock `override_t` onward."""

    override_t: int | None = Field(default=None, ge=0, le=2100)
    overrides: dict[str, float] = Field(default_factory=dict, max_length=10)


class DecisionRequest(TimelineRequest):
    """Match inputs plus the decision point (seconds)."""

    t: int = Field(ge=0, le=2100)


class CounterRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    role: Role
    enemy: str = Name
    locked: list[str] = Field(default_factory=list, max_length=60)
    pool: list[str] | None = Field(default=None, max_length=40)
    side: Side = "blue"


class StrongIntoRequest(BaseModel):
    """One champion in one role: which lane opponents it does best against (D-112)."""

    model_config = ConfigDict(extra="forbid")
    role: Role
    champion: str = Name
    side: Side = "blue"


class ItemClockRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    champion: str = Name
    role: Role
    enemy: str | None = Field(default=None, max_length=40)
    clock_s: int = Field(ge=0, le=4000)
    gold: int = Field(ge=0, le=20000)
    owned: list[str] | None = Field(
        default=None,
        max_length=7,
        description="items the player owns; with it the next item skips them and 'behind' can fire",
    )


class StateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    our_team: str = Field(min_length=1, max_length=20)
    their_team: str = Field(min_length=1, max_length=20)
    side: Side = "blue"
    t: int = Field(ge=0, le=2100)
    overrides: dict[str, float] = Field(default_factory=dict, max_length=10)


class PlanTimelineRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    our_team: str = Field(min_length=1, max_length=20)
    their_team: str = Field(min_length=1, max_length=20)
    ours: list[Pick] = Field(min_length=5, max_length=5)
    side: Side = "blue"


class CurrentDraft(BaseModel):
    """The game being drafted now: picks so far (with roles) and bans so far."""

    model_config = ConfigDict(extra="forbid")
    ours: list[Pick] = Field(default_factory=list, max_length=5)
    theirs: list[Pick] = Field(default_factory=list, max_length=5)
    bans: list[str] = Field(default_factory=list, max_length=10)


class DraftRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    our_team: str = Field(min_length=1, max_length=20)
    their_team: str = Field(min_length=1, max_length=20)
    series_picks: list[list[str]] = Field(default_factory=list, max_length=4)
    game_number: int = Field(default=1, ge=1, le=5)
    current: CurrentDraft | None = None
    pick_role: Role | None = None
    side: Side = "blue"


class ScoutRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    team: str = Field(min_length=1, max_length=20)


# -- responses ----------------------------------------------------------------------------


class Quant(BaseModel):
    p25: float | None = None
    p50: float | None = None
    p75: float | None = None
    n: int
    low_data: bool
    scope: str | None = None


class LaneReport(BaseModel):
    role: Role
    ours: str
    theirs: str
    p_win: float
    n: int
    low_data: bool
    ci80: list[float] | None
    gd15: float | None
    lane_kill_rate: float | None
    lane_death_rate: float | None
    source: str
    p_lane: float | None = None  # blended lane estimate (D-109); Match Prep lanes only
    p_fair: float | None = Field(
        default=None,
        description="lane measured against the side's even lane (0.5 = as good as a mirror lane);"
        " thresholds read it (audit H1). Match Prep lanes only",
    )
    estimate_source: str | None = None  # "matchup" | "form" | "form + matchup"
    basis_games: int | None = None
    counted: bool | None = None


class CounterRow(LaneReport):
    champion: str
    core_path: str | None


class Reply(BaseModel):
    reply: str
    p: float
    n: int
    fallback: bool


class Step(BaseModel):
    t: int
    action: str
    wp_after: float
    dwp: float
    n: int
    replies: list[Reply]


class LineOut(BaseModel):
    value: float
    steps: list[Step]


class ReplyOutcome(Reply):
    wp: float = Field(description="our win chance after this reply (M1 at its next state)")


class FailOutcome(BaseModel):
    label: str
    wp: float


class OptionOut(BaseModel):
    action: str
    wp_after: float
    dwp: float
    ci90: list[float]
    n: int
    share_of_similar_teams: float
    neighbour_distance: float | None = Field(
        default=None, description="Mean standardised distance to the matched pro states (D-156)"
    )
    replies: list[ReplyOutcome] = Field(default_factory=list)  # D-140: their answers to this move
    fail: FailOutcome | None = None  # D-140: our win chance if this move fails


class DecisionOut(BaseModel):
    t: int
    start_wp: float
    line: LineOut
    alternatives: list[LineOut]
    branches: dict[str, LineOut]
    options: list[OptionOut]
    pruned: list[dict[str, Any]]
    caveat: str


class SituationalItem(BaseModel):
    item: str
    why: str
    n: int
    target_s: float | None


class BuildOut(BaseModel):
    champion: str
    role: Role
    core: list[dict[str, Any]]
    situational: list[SituationalItem]


class SpikeWindow(BaseModel):
    kind: Literal["fight", "danger"]
    model_config = ConfigDict(populate_by_name=True)
    start: int = Field(alias="from")
    to: int


class SpikesOut(BaseModel):
    curve: list[dict[str, float]]
    windows: list[SpikeWindow]
    spikes: list[dict[str, Any]]


class TeamRef(BaseModel):
    id: str
    name: str


class Verdict(BaseModel):
    start_wp: float
    basis: str
    lane_edge: float = Field(description="win_chance - start_wp (audit H1)")
    win_chance: float = Field(
        description="sigmoid(logit(start) + 1/5 x sum of counted lanes' log-odds edge over p_even)"
    )
    p_even: float = Field(description="the side's even lane: M2 win chance of a mirror lane")
    lanes_counted: int = 0  # lanes with 10+ games of basis (the only ones in the win chance)


class MatchPrepOut(BaseModel):
    our_team: TeamRef
    their_team: TeamRef
    side: Side
    game_number: int
    verdict: Verdict
    lanes: list[LaneReport]
    spikes: SpikesOut
    plan: DecisionOut
    builds: list[BuildOut]
    opponent: dict[str, Any]
    fearless: dict[str, Any]


class Inventory(BaseModel):
    items: list[dict[str, Any]]
    items_owned_p50: float | None
    n: int
    low_data: bool
    scope: str


class NextItem(BaseModel):
    item: str
    typical_s: float | None
    share: float
    n: int
    low_data: bool


class SafeLine(BaseModel):
    depth: float
    n: int
    low_data: bool
    share_of_deaths_past_line: float


class Risk(BaseModel):
    p: float
    n: int
    low_data: bool


class OurCard(BaseModel):
    role: Role
    champion: str
    gold: Quant | None
    level: Quant | None
    inventory: Inventory
    next_item: NextItem | None
    safe_line: SafeLine | None
    gank_risk: Risk | None


class TheirCard(BaseModel):
    role: Role
    champion: str
    gold: Quant | None
    level: Quant | None


class WinPoint(BaseModel):
    t: int
    p: float
    basis: str
    n: int | None = None


class Jungler(BaseModel):
    zones: list[dict[str, Any]]
    n: int
    low_data: bool
    scope: str


class Frame(BaseModel):
    t: int
    phase: str
    wp: WinPoint
    ours: list[OurCard]
    theirs: list[TheirCard]
    enemy_jungler: Jungler | None


class TimelineOut(BaseModel):
    our_team: str
    their_team: str
    side: Side
    step_s: int
    frames: list[Frame]
    spikes: SpikesOut
    objectives: list[dict[str, Any]]
    threat_zones: dict[str, list[dict[str, Any]]]
    enemy_expectations: list[dict[str, Any]]
    decision_points: list[int]
    notes: list[str]


class ComfortPick(BaseModel):
    champion: str
    n: int
    wr: float
    low_data: bool


class PlayerComfort(BaseModel):
    player: str
    comfort: list[ComfortPick]


class PoolPick(BaseModel):
    champion: str
    n: int
    wr: float


class BanOption(BaseModel):
    champion: str
    score: float
    role: str | None
    player: str | None
    n: int
    wr: float | None
    prior: float
    low_data: bool
    team_picks: int = 0
    team_wins: int = 0
    team_wr: float | None = None
    team_edge: float | None = None
    base_wr: float | None = None
    team_low_data: bool = True


class PickOption(BaseModel):
    champion: str
    role: str
    player_n: int
    player_wr: float | None
    vs: str | None
    p_win: float | None
    n: int
    low_data: bool
    source: str


class DraftBoardOut(BaseModel):
    game_number: int
    locked: list[str]
    unavailable: list[str]
    their_pools: dict[str, PlayerComfort]
    ban_suggestions: list[BanOption]
    pick_role: str | None
    pick_suggestions: list[PickOption]
    our_pools: dict[str, list[PoolPick]]
    note: str


class ShiftPick(BaseModel):
    champion: str
    n: int
    games: int
    share: float


class ShiftGame(BaseModel):
    game_number: int
    games: int
    low_data: bool
    picks: list[ShiftPick]
    bans: list[ShiftPick]
    main_share: float | None


class ShiftChange(BaseModel):
    champion: str
    early_n: int
    late_n: int
    delta: float


class DraftShiftOut(BaseModel):
    team_id: str
    team: str
    games: list[ShiftGame]
    early_games: int
    late_games: int
    low_data: bool
    more_late: list[ShiftChange]
    less_late: list[ShiftChange]


class ChampionRow(BaseModel):
    champion: str
    main_role: str | None
    role_picks: dict[str, int]
    picks: int
    wins: int
    bans: int
    pick_rate: float
    ban_rate: float
    presence: float
    win_rate: float | None
    low_data: bool


class TeamChampionRow(BaseModel):
    """One team's record on one champion; `shrunk_wr` is pulled toward `base_wr` (K = 10 games)."""

    team_id: str
    team: str
    champion: str
    picks: int
    wins: int
    win_rate: float
    shrunk_wr: float
    base_wr: float
    edge: float
    bans_against: int
    n: int
    low_data: bool
    locked: bool = False


class ChampionTeamsOut(BaseModel):
    champion: str
    patch: str | None
    games: int
    base_wr: float | None
    rows: list[TeamChampionRow]


class OrgSummary(BaseModel):
    """Record and form over a window; each rate's n is `games` (or `gd15_n` for gold at 15)."""

    games: int
    wins: int
    losses: int
    win_rate: float | None
    avg_duration_s: float | None
    avg_gd15: float | None
    gd15_n: int
    first_dragon_rate: float | None
    first_baron_rate: float | None
    kills_per_game: float | None
    deaths_per_game: float | None
    low_data: bool


class SideCount(BaseModel):
    games: int
    wins: int


class OrgH2HRow(OrgSummary):
    opp_id: str
    opp: str
    blue: SideCount
    red: SideCount


class OrgRosterRow(BaseModel):
    role: str
    player: str
    games: int


class OrgChampion(BaseModel):
    champion: str
    n: int
    wins: int | None = None


class OrgIdentity(BaseModel):
    lead_conversion: float | None
    comeback_rate: float | None
    grub_share: float | None
    dragon_share: float | None
    blind_pick_share: float | None
    n: int
    lead_n: int | None = Field(
        default=None, description="games led by 2,000+ at 15:00 (lead_conversion's n)"
    )
    behind_n: int | None = Field(
        default=None, description="games trailed by 2,000+ at 15:00 (comeback_rate's n)"
    )


class OrgOut(BaseModel):
    team_id: str
    team: str
    patch: str | None
    patches: list[str]
    record: OrgSummary
    sides: dict[str, OrgSummary]
    roster: list[OrgRosterRow]
    identity: OrgIdentity | None
    picks: list[OrgChampion]
    bans: list[OrgChampion]
    signature_picks: list[TeamChampionRow]
    head_to_head: list[OrgH2HRow]


class PatchSplit(BaseModel):
    patch: str
    games: int
    wins: int


class MatchupChampion(BaseModel):
    champion: str
    picks: int
    wins: int


class MatchupDetailOut(BaseModel):
    team_id: str
    opp_id: str
    opp: str
    patch: str | None
    summary: OrgSummary
    per_patch: list[PatchSplit]
    our_champions: list[MatchupChampion]
    their_champions: list[MatchupChampion]


class BuildPath(BaseModel):
    items: list[str]
    n: int
    low_data: bool


class UsualPick(BaseModel):
    champion: str
    picks: int
    wins: int
    usage_score: float | None = None
    shrunk_wr: float | None
    base_wr: float | None = Field(
        default=None, description="other teams' win rate on the champion (the shrink prior)"
    )
    edge: float | None
    low_data: bool
    build: BuildPath | None


class RolePicks(BaseModel):
    role: str
    player: str | None
    player_games: int
    champions: list[UsualPick]


class Play(BaseModel):
    """One fact for "Possible game plays"; the client renders it as a fixed sentence by `kind`."""

    kind: str
    n: int
    low_data: bool
    side: str | None = None
    lane: str | None = None
    objective: str | None = None
    path: str | None = None
    share: float | None = None
    t: float | None = None
    value: float | None = None


class StyleSummary(BaseModel):
    """How their games go when they start fast or slow (D-139)."""

    style: Literal["fast", "slow"]
    games: int
    win_rate: float | None
    gd15: float | None
    first_dragon: float | None
    first_herald: float | None
    first_grub: float | None
    first_tower: float | None
    avg_duration_s: float | None
    kills10: float | None
    n: int
    low_data: bool


class PlaybookOut(BaseModel):
    team_id: str
    team: str
    patch: str | None
    patches: list[str]
    form: OrgSummary
    roles: list[RolePicks]
    plays: list[Play]
    signature_picks: list[TeamChampionRow]
    bans: list[OrgChampion]
    styles: list[StyleSummary] = Field(default_factory=list)
    kills10_cut: float | None = Field(None, description="league median team kills at 10:00")


class DraftScoreRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    our_team: str = Field(min_length=1, max_length=20)
    their_team: str = Field(min_length=1, max_length=20)
    side: Side = "blue"
    ours: list[Pick] = Field(default_factory=list, max_length=5)
    theirs: list[Pick] = Field(default_factory=list, max_length=5)
    series_picks: list[list[str]] = Field(default_factory=list, max_length=4)
    patch: str | None = Field(default=None, max_length=10)
    settings: SettingsIO | None = None  # preview unsaved values (Settings screen)


class FormPart(BaseModel):
    source: str  # "player" | "team" | "none"
    games: int
    wins: int
    overall_wr: float
    shrunk_wr: float
    form: float


class LaneScore(BaseModel):
    p_win: float  # blended estimate (D-109)
    p_fair: float = Field(
        description="lane measured against the side's even lane (0.5 = as good as a mirror lane);"
        " cover, favoured and behind read it (audit H1)"
    )
    n: int  # matchup games
    low_data: bool
    counted: bool  # included in the win chance (10+ games of basis)
    source: str  # "matchup" | "form" | "form + matchup"
    basis_games: int
    p_matchup: float
    prior: float
    prior_weight: float
    form_ours: FormPart
    form_theirs: FormPart


class TheirComfort(BaseModel):
    picks: int
    wins: int
    edge: float
    base_wr: float | None = Field(default=None, description="other teams' win rate on it")


class Comfort(BaseModel):
    player: str | None
    games: int
    wins: int
    win_rate: float | None
    level: Literal["high", "medium", "low"]
    low_data: bool


class Answer(BaseModel):
    champion: str
    p_win: float
    n: int
    low_data: bool
    in_pool: bool


class RoleScore(BaseModel):
    role: str
    ours: str | None
    theirs: str | None
    expected_enemy: str | None
    lane: LaneScore | None
    their_comfort: TheirComfort | None = None
    ours_role_games: int | None  # pro games of our pick in this role; < 10 = off-role warning
    theirs_role_games: int | None
    comfort: Comfort | None
    answer: Answer | None


class StartTeam(BaseModel):
    """One team's record on the side it plays here (D-144)."""

    team: str
    side: Side
    wins: int
    games: int
    rate: float = Field(description="win rate pulled toward the league rate for that side")
    raw: float | None = None
    league: float
    league_wins: int = 0
    league_games: int = 0
    k: float = Field(description="games of league average blended in (empirical Bayes)")
    low_data: bool


class StartTerms(BaseModel):
    """The start formula's terms on the log-odds scale (D-146)."""

    side: float
    ours: float
    theirs: float
    total: float


class StartCoverage(BaseModel):
    """What links the two teams' records (D-147)."""

    shared_opponents: int
    h2h_games: int
    comparable: bool = Field(description="2+ shared opponents or any head-to-head game")
    team_records: bool = True  # Settings: off means side only for every pair (D-152)


class StartStep(BaseModel):
    """One step of the start: the chance after adding this input (D-145)."""

    key: Literal["side", "ours", "theirs"]
    label: str
    value: float
    delta: float | None


class OverallScore(BaseModel):
    win_chance: float
    start_wp: float = Field(description="side start plus both teams' side records (D-144)")
    side_wp: float | None = None
    team_edge: float | None = None
    teams: list[StartTeam] = Field(default_factory=list)
    start_steps: list[StartStep] = Field(default_factory=list)
    their_view: float | None = None
    start_terms: StartTerms | None = None
    start_swapped: float | None = None
    start_coverage: StartCoverage | None = None
    lane_edge: float = Field(description="win_chance - start_wp (audit H1)")
    p_even: float | None = Field(
        default=None, description="the side's even lane: M2 win chance of a mirror lane"
    )
    n_lanes: int
    n_lanes_shown: int
    basis: str


class ScorePart(BaseModel):
    score: float | None
    n: int
    covered: int | None = None


class LanesPart(BaseModel):
    mean_p_win: float | None
    n: int


class DraftScoreOut(BaseModel):
    overall: OverallScore
    lanes: LanesPart
    comfort: ScorePart
    coverage: ScorePart
    roles: list[RoleScore]


class UsageSettingsIO(BaseModel):
    model_config = ConfigDict(extra="forbid")
    weight_win_rate: float = Field(ge=0.0, le=1.0)
    prior_games: float = Field(ge=0.0, le=50.0)
    games_cap: int = Field(ge=5, le=100)
    min_games: int = Field(ge=1, le=20)


class LaneSettingsIO(BaseModel):
    model_config = ConfigDict(extra="forbid")
    form_prior_games: float = Field(ge=0.0, le=50.0)
    cover_threshold: float = Field(ge=0.5, le=0.7)
    min_player_games: int = Field(ge=1, le=20)
    push_at: float = Field(default=0.53, ge=0.5, le=0.6)
    survive_at: float = Field(default=0.47, ge=0.4, le=0.5)


class SettingsIO(BaseModel):
    model_config = ConfigDict(extra="forbid")
    usage: UsageSettingsIO
    lane: LaneSettingsIO | None = None  # omitted = keep the current lane settings
    # D-152: omitted = keep the current values. Bounds live once, in stratejaiz.settings.
    draft: DraftSettings | None = None
    dragons: DragonSettings | None = None
    insights: InsightSettings | None = None


class SettingsOut(BaseModel):
    current: SettingsIO
    defaults: SettingsIO
    read_only: bool


class UsageRow(BaseModel):
    role: str
    champion: str | None
    games: int = 0
    wins: int = 0
    win_rate: float | None = None
    shrunk_wr: float | None = None
    base_wr: float | None = None
    volume: float | None = None
    score: float | None = None
    n: int = 0
    low_data: bool = True


class LineupOut(BaseModel):
    team_id: str
    team: str
    patch: str | None
    rows: list[UsageRow]


class PreviewRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    settings: SettingsIO
    team: str = Field(min_length=1, max_length=20)
    patch: str | None = Field(default=None, max_length=10)


class PreviewOut(BaseModel):
    team: str
    patch: str | None
    roles: dict[str, list[UsageRow]]


class ChampionStatsOut(BaseModel):
    games: int
    patch: str | None
    patches: list[str]
    rows: list[ChampionRow]


class MetaOut(BaseModel):
    teams: list[dict[str, Any]]
    rosters: dict[str, dict[str, Any]]
    champions: dict[str, list[str]]
    roles: list[Role]
    items: list[str]
    zones: list[str]
    map: dict[str, Any]
    ddragon_version: str
    champion_images: dict[str, dict[str, str | None]]
    item_images: dict[str, str]
    minimap: str


class ErrorBody(BaseModel):
    code: str
    message: str


class ErrorEnvelope(BaseModel):
    error: ErrorBody


# --- Game plan (Match Prep as a game sheet, D-110) ---


class GamePlanRequest(MatchRequest):
    """Match inputs plus the what-if scenario key (`plan` = the game goes to plan)."""

    scenario: str = Field(default="plan", min_length=1, max_length=30)


class ScenarioRef(BaseModel):
    key: str
    label: str
    t: int | None
    overrides: dict[str, float]


class PlanEstimate(BaseModel):
    start_wp: float
    lane_edge: float
    lanes_counted: int
    wp: float
    p_even: float | None = Field(
        default=None, description="the side's even lane: M2 win chance of a mirror lane"
    )


class TheirComfortPick(BaseModel):
    role: Role
    champion: str
    games: int
    wins: int
    edge: float
    base_wr: float | None = Field(default=None, description="other teams' win rate on it")
    n: int


class MinuteWindow(BaseModel):
    model_config = ConfigDict(populate_by_name=True)
    start: int = Field(alias="from")
    to: int


class PlanWindows(BaseModel):
    ours: list[SpikeWindow]
    theirs: list[SpikeWindow]


class Snowball(BaseModel):
    lead_conversion: float
    comeback_rate: float
    n: int = Field(description="games they led by 2,000+ at 15:00 (lead_conversion's n)")
    lead_n: int | None = Field(default=None, description="games led by 2,000+ at 15:00")
    behind_n: int | None = Field(default=None, description="games trailed by 2,000+ at 15:00")
    low_data: bool = Field(description="either n under 10")


class ObjectiveHabit(BaseModel):
    objective: str
    their_first_rate: float
    t: float | None
    n: int
    low_data: bool


class WinConditions(BaseModel):
    edges: list[LaneReport]
    weak: list[LaneReport]
    lanes_counted: int
    their_comfort: list[TheirComfortPick]
    windows: PlanWindows
    snowball: Snowball | None
    objective: ObjectiveHabit | None


class JunglerSpot(BaseModel):
    t: int
    zone: str
    label: str
    p: float
    n: int
    low_data: bool
    scope: str


class GankPeak(BaseModel):
    lane: str
    t: int
    p: float
    n: int
    low_data: bool


class SpikeAt(BaseModel):
    champion: str
    spike: str
    t: int


class Danger(BaseModel):
    jungler: JunglerSpot | None
    first_gank: GankPeak | None
    their_spikes: list[SpikeAt]


class Timing(BaseModel):
    t: int
    kind: Literal["objective", "spike", "drop"]
    objective: str | None = None
    lane: str | None = None
    share: float | None = None
    their_first_rate: float | None = None
    team: Literal["ours", "theirs"] | None = None
    champion: str | None = None
    spike: str | None = None
    n: int | None


class GoldTarget(BaseModel):
    role: Role
    champion: str
    gold_p50: int
    n: int
    low_data: bool


class PhaseWindows(BaseModel):
    ours: list[MinuteWindow]
    theirs: list[MinuteWindow]


class PhasePlan(BaseModel):
    key: Literal["laning", "mid", "late"]
    name: str
    from_s: int
    to_s: int
    decision_s: int
    scenario_applied: bool
    windows: PhaseWindows
    start_wp: float
    options: list[OptionOut]
    line: LineOut
    caveat: str
    timings: list[Timing]
    danger: Danger
    gold: list[GoldTarget]


class TheirLaner(BaseModel):
    role: Role
    champion: str
    player_id: str | None
    first_r_s: float | None
    r_n: int
    first_roam_s: float | None
    early_kills_per_game: float | None
    player_n: int


class CoreBuild(BaseModel):
    items: list[str]
    n: int
    win_rate: float
    low_data: bool


class PlanItem(BaseModel):
    item: str
    why: str
    n: int


class LanePlan(BaseModel):
    role: Role
    ours: str
    theirs: str
    p_lane: float
    p_fair: float | None = Field(
        default=None,
        description="lane measured against the side's even lane; push / survive read it (H1)",
    )
    counted: bool
    basis_games: int
    n: int
    style: Literal["push", "even", "survive"]
    gd15: float | None
    lane_kill_rate: float | None
    lane_death_rate: float | None
    gank_peak: GankPeak | None
    jungler: JunglerSpot | None
    their_laner: TheirLaner | None
    core: CoreBuild | None
    situational: list[PlanItem]


class NextShare(BaseModel):
    action: str
    share: float
    n: int | None = None  # games where this follow-up came next (league cards, D-149)
    win_after: float | None = Field(
        default=None, description="Mean win chance 3 min later when this follow-up came next"
    )
    their_share: float | None = Field(
        default=None, description="This opponent's share of the same follow-up"
    )


class IfThen(BaseModel):
    trigger: str
    n: int
    dwp_mean: float | None  # empty for cards from this opponent's own games (D-118)
    low_data: bool
    scope: Literal["league", "them"] = "league"
    when: list[int] | None = Field(
        default=None, description="Clock seconds: 25th percentile, median, 75th percentile"
    )
    their_n: int = 0  # this opponent's trigger count behind their_share
    next: list[NextShare]


class StoryReply(BaseModel):
    reply: str
    p: float
    n: int
    low_data: bool


class RunnerUp(BaseModel):
    action: str
    dwp: float


class StoryBeat(BaseModel):
    """One Play beat (D-111); fields beyond t/kind/phase depend on the kind."""

    t: int
    kind: Literal["phase", "decision", "line", "objective", "drop", "baron", "gank", "spike"]
    phase: Literal["laning", "mid", "late"]
    action: str | None = None
    dwp: float | None = None
    n: int | None = None
    wp_after: float | None = None
    runner_up: RunnerUp | None = None
    reply: StoryReply | None = None
    objective: str | None = None
    their_first_rate: float | None = None
    lane: str | None = None
    p: float | None = None
    low_data: bool | None = None
    team: Literal["ours", "theirs"] | None = None
    champion: str | None = None
    role: Role | None = None
    spike: str | None = None
    towers: float | None = None
    ended: float | None = None
    barons: int | None = None


class SpikeCount(BaseModel):
    minute: int
    ours: float
    theirs: float


class GamePlanOut(BaseModel):
    our_team: TeamRef
    their_team: TeamRef
    side: Side
    scenario: str
    scenarios: list[ScenarioRef]
    estimate: PlanEstimate
    conditions: WinConditions
    phases: list[PhasePlan]
    story: list[StoryBeat]
    spike_curve: list[SpikeCount]
    lanes: list[LanePlan]
    if_then: list[IfThen]
    notes: list[str]


# --- Vision (control-ward habits, D-115) ---


class WardHex(BaseModel):
    x: int
    y: int
    wards: int
    share: float
    league_share: float


class WardZone(BaseModel):
    zone: str
    label: str
    x: int
    y: int
    wards: int
    share: float
    league_share: float
    low_data: bool


class WardSummary(BaseModel):
    wards: int
    games: int
    per_game: float
    deep_share: float
    first_s_p50: int | None
    first_n: int


class VisionPhase(BaseModel):
    phase: Literal["laning", "mid", "late"]
    team: WardSummary | None
    league: WardSummary | None
    low_data: bool
    hexes: list[WardHex]
    spots: list[WardZone]
    gaps: list[WardZone]


class WardRole(BaseModel):
    role: Role
    per_game: float
    league_per_game: float
    games: int
    low_data: bool


class VisionOut(BaseModel):
    team_id: str
    team: str
    side: Side
    phases: list[VisionPhase]
    roles: list[WardRole]
    notes: list[str]


# --- Dragons and Herald (D-116) ---


class DrakeElement(BaseModel):
    element: str
    drakes: int
    taken: int
    share: float | None
    soul_games: int
    soul_wins: int
    soul_wr: float | None
    league_soul_games: int
    league_soul_wr: float | None
    low_data: bool


class DrakeSummary(BaseModel):
    games: int
    first_drake_share: float | None
    soul_share: float | None
    soul_games: int
    soul_s_p50: int | None
    elder_games: int
    elder_taken: int
    elder_share: float | None


class HeraldLane(BaseModel):
    lane: Literal["mid", "bot", "top", "river", "other"]
    drops: int
    share: float | None
    league_share: float | None
    t_p50: int | None
    delay_p50: int | None
    converted: int | None
    conversion: float | None
    low_data: bool


class HeraldPoint(BaseModel):
    x: int
    y: int
    drops: int


class HeraldReport(BaseModel):
    drops: int
    lanes: list[HeraldLane]
    points: list[HeraldPoint]


class DragonsOut(BaseModel):
    team_id: str
    team: str
    side: Side
    elements: list[DrakeElement]
    fight_for: list[str]
    give_up: list[str]
    summary: DrakeSummary | None
    league: DrakeSummary | None
    herald: HeraldReport
    league_herald: HeraldReport


# --- Baron and teamfights (D-117) ---


class BaronWindow(BaseModel):
    barons: int
    towers: float | None
    inhibitors: float | None
    kills: float | None
    kills_back: float | None
    ended_share: float | None
    swing: int | None
    swing_n: int
    low_data: bool


class BaronFirst(BaseModel):
    games: int
    took_first_share: float | None
    first_s_p50: int | None
    low_data: bool


class FightPhase(BaseModel):
    phase: Literal["laning", "mid", "late"]
    fights: int
    wins: int
    losses: int
    win_share: float | None
    league_win_share: float | None
    games: int
    per_game: float | None
    dead_s: float | None
    league_dead_s: float | None
    deaths: int
    low_data: bool


class FollowShare(BaseModel):
    next: Literal["tower", "dragon", "baron", "inhibitor", "reset"]
    share: float | None
    n: int


class FollowUp(BaseModel):
    n: int
    low_data: bool
    next: list[FollowShare]


class FightHex(BaseModel):
    x: int
    y: int
    fights: int
    wins: int


class FightsOut(BaseModel):
    team_id: str
    team: str
    side: Side
    took: BaronWindow | None
    gave: BaronWindow | None
    league: BaronWindow | None
    first: BaronFirst | None
    league_first: BaronFirst | None
    phases: list[FightPhase]
    after_win: FollowUp
    after_ace: FollowUp
    league_after_win: FollowUp
    hexes: list[FightHex]


# --- Player duels (D-119) ---


class DuelsRequest(MatchRequest):
    """Match inputs plus the scope: all of a player's games, or only on this champion."""

    scope: Literal["all", "champion"] = "all"


class DuelMetric(BaseModel):
    metric: Literal["cs", "gold", "damage", "vision", "kp", "deaths"]
    value: float | None
    role_avg: float | None
    rel: float | None
    better: bool | None


class DuelSide(BaseModel):
    player_id: str
    player: str
    champion: str
    games: int
    role_games: int
    low_data: bool
    metrics: list[DuelMetric]


class Duel(BaseModel):
    role: Role
    ours: DuelSide | None
    theirs: DuelSide | None


class Standout(DuelMetric):
    team: Literal["ours", "theirs"]
    role: Role
    player: str
    champion: str
    games: int


class DuelsOut(BaseModel):
    scope: Literal["all", "champion"]
    duels: list[Duel]
    standouts: list[Standout]


# --- Ranked insights (D-122) ---


class InsightsRequest(MatchRequest):
    """Match inputs plus the page: the opponent scouting story or our game plan."""

    scope: Literal["opponent", "plan", "heroes"] = "opponent"


class Receipt(BaseModel):
    """Where a card's numbers come from (D-135)."""

    games: int
    patches: str
    last_game: str | None
    fresh: bool = Field(description="some of these games fall in the two newest patches")


class Evidence(BaseModel):
    title: str
    cols: list[str]
    rows: list[list[str]]
    method: str
    receipt: Receipt | None = None


class Insight(BaseModel):
    id: str
    kind: str
    tone: Literal["us", "them", "gold"]
    category: str
    big: str
    headline: str
    value: float
    baseline: float
    base_label: str
    n: int | None
    low_data: bool
    effect: float
    confidence: float
    score: float
    evidence: Evidence
    champion: str | None = None  # the champion the card is about (Heroes insights)
    phase: str | None = None  # the game phase a card belongs to, when it has one (thesis)
    ci_low: float | None = None  # 95% Wilson interval for rate cards (D-136)
    ci_high: float | None = None
    certainty: Literal["clear", "maybe"] | None = None  # BH at 10% FDR; None = not a rate
    facts: list[str] = Field(default_factory=list)  # other findings on the same champion (Heroes)
    stance: Literal["fight_for", "give_up", "even"] | None = Field(
        default=None, description="dragon cards: against the Settings lines (audit M6)"
    )
    lane: str | None = None  # Herald cards: the lane of the drop


class DraftInsight(Insight):
    """A draft story card: an insight plus the suggested option and the champion it is about."""

    action: str
    champion: str | None
    them: bool


class DraftStoryRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    our_team: str = Field(min_length=1, max_length=20)
    their_team: str = Field(min_length=1, max_length=20)
    side: Side = "blue"
    ours: list[Pick] = Field(default_factory=list, max_length=5)
    theirs: list[Pick] = Field(default_factory=list, max_length=5)
    bans: list[str] = Field(default_factory=list, max_length=10)
    series_picks: list[list[str]] = Field(default_factory=list, max_length=4)
    patch: str | None = Field(default=None, max_length=10)


class DraftStoryOut(BaseModel):
    phase: Literal["ban1", "pick1", "ban2", "pick2", "done"]
    phase_label: str
    headline: str
    lead: str
    win_chance: float
    start_wp: float
    story: list[DraftInsight]
    quiet: list[DraftInsight]


class CoachPick(BaseModel):
    model_config = ConfigDict(extra="forbid")
    who: Literal["ours", "theirs"]
    champion: str = Name
    role: Role


class CoachRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    our_team: str = Field(min_length=1, max_length=20)
    their_team: str = Field(min_length=1, max_length=20)
    side: Side = "blue"
    first_pick: Side = Field(
        default="blue", description="the side that picks first (separate from side since 2026)"
    )
    sequence: list[CoachPick] = Field(default_factory=list, max_length=10)
    series_picks: list[list[str]] = Field(default_factory=list, max_length=4)
    patch: str | None = Field(default=None, max_length=10)


class CoachReply(BaseModel):
    """Our side of a lane: the pick we already have there, our best answer, or none."""

    kind: Literal["holds", "answer", "none"]
    champion: str | None
    p: float | None = Field(description="our lane win chance (shrunk), 10+ games of the pairing")
    n: int
    blended: bool = Field(
        default=False,
        description="lane as the draft score counts it: pro "
        "matchup games blended with both players' form (basis games in n)",
    )


class CoachResponse(BaseModel):
    champion: str
    picks: int = Field(description="times they picked it next after facing the champion")
    n: int = Field(description="times they picked after facing the champion")
    low_data: bool
    role: str | None = None
    reply: CoachReply | None = None
    delta: float | None = Field(default=None, description="our win-chance change if they pick it")


class CoachOption(BaseModel):
    champion: str
    role: Role
    reason: Literal["beats", "comfort", "deny"]
    vs: str | None = None
    p: float | None = None
    n: int | None = None
    games: int | None = None
    wins: int | None = None
    share: float | None = None
    delta: float = Field(description="win-chance change if we take it (vs their likely lane pick)")
    vs_champion: str | None
    their_answer: CoachResponse | None
    faced: int


class CoachUsual(BaseModel):
    champion: str
    role: Role
    games: int
    wins: int
    share: float = Field(description="share of their games on it")
    delta: float | None = None
    vs: str | None = None
    rare: bool = False
    reply: CoachReply


class CoachPoolRow(BaseModel):
    champion: str
    p: float
    n: int
    record: str | None
    role: str
    reply: CoachReply
    delta: float | None = Field(default=None, description="our win-chance change if they pick it")


class CoachAnswer(BaseModel):
    to: str
    role: str
    faced: int
    responses: list[CoachResponse]
    pool: list[CoachPoolRow]


class CoachDrift(BaseModel):
    champion: str
    role: str
    share: float
    games: int
    usual: str | None


class CoachOut(BaseModel):
    step: int
    label: str
    who: Literal["ours", "theirs"] | None
    order: list[Literal["ours", "theirs"]]
    labels: list[str] = Field(default_factory=list, description="B1 / R1 ... for the ten steps")
    first_pick: Side = "blue"
    win_chance: float
    start_wp: float
    side_wp: float | None = None
    start_teams: list[StartTeam] = Field(default_factory=list)
    start_steps: list[StartStep] = Field(default_factory=list)
    their_view: float | None = None
    start_terms: StartTerms | None = None
    start_swapped: float | None = None
    start_coverage: StartCoverage | None = None
    options: list[CoachOption]
    threats: list[CoachUsual]
    usual: list[CoachUsual]
    answers: list[CoachAnswer]
    drift: CoachDrift | None


class ScoreArea(BaseModel):
    key: Literal["early", "objectives", "teamfights", "vision", "comfort"]
    label: str
    value: float | None
    display: str
    league: float | None
    league_display: str | None = None
    percentile: int | None = Field(description="0-100 against teams with 10+ games")
    n: int
    low_data: bool
    teams: int | None = None
    method: str


class ShapePoint(BaseModel):
    minute: int
    gold_diff: float = Field(description="their average gold lead at this minute")


class ScorecardOut(BaseModel):
    team_id: str
    team: str
    games: int
    shape: list[ShapePoint] = Field(default_factory=list)
    shape_n: int = 0
    overall: int | None = Field(description="mean of the area percentiles (form, not a forecast)")
    areas: list[ScoreArea]
    low_data: bool


class ThesisChapter(BaseModel):
    phase: Literal["laning", "mid", "late"]
    label: str
    title: str
    headline: str
    n: int | None
    low_data: bool
    tone: Literal["us", "them"]
    card_id: str
    certainty: Literal["clear", "maybe"] | None = None


class Thesis(BaseModel):
    """One sentence and up to three chapters from the opponent cards (D-135)."""

    text: str
    chapters: list[ThesisChapter]


class InsightsOut(BaseModel):
    scope: Literal["opponent", "plan", "heroes"]
    headline: str
    lead: str
    story: list[Insight]
    quiet: list[Insight]
    thesis: Thesis | None = None


# -- Build Lab -----------------------------------------------------------------------------


class LabCorePath(BaseModel):
    """The most common first three completed items, with how often that path won."""

    items: list[str]
    n: int
    wins: int
    win_rate: float
    share: float = Field(description="share of the champion's games in this role on this path")
    low_data: bool


class LabBoots(BaseModel):
    """Most-owned upgraded boots at 20:00 (basic Boots are not tracked)."""

    item: str
    share: float = Field(description="share of games owning these boots at 20:00")
    n: int = Field(description="games owning these boots at 20:00")
    games: int = Field(description="games of the champion in this role still running at 20:00")
    p50_s: int | None = Field(
        description="first 30 s tick by which half of the 20:00 owners had them (approximate)"
    )
    low_data: bool


class LabTiming(BaseModel):
    item: str
    p50_s: int | None = Field(description="median first purchase clock, seconds")
    share: float | None = Field(description="share of games the item was built")
    n: int
    low_data: bool


class LabBuild(BaseModel):
    core: LabCorePath | None
    boots: LabBoots | None
    timings: list[LabTiming]


class LabCounterItem(BaseModel):
    """An item that won more often when built against this champion in its lane."""

    item: str
    lift: float = Field(description="shrunk win rate with the item / matchup win rate")
    n: int
    builders: int = Field(description="distinct champions whose rows were pooled")
    low_data: bool


class LabPartner(BaseModel):
    partner: str
    partner_role: Role
    n: int
    wins: int
    win_rate: float
    win_rate_shrunk: float = Field(description="shrunk toward the champion's own win rate (K)")
    prior: float = Field(description="the champion's own win rate in this role")
    low_data: bool


class LabSynergy(BaseModel):
    best: list[LabPartner]
    worst: list[LabPartner]


class ChampionLabOut(BaseModel):
    champion: str
    role: Role
    vs: str | None
    build: LabBuild
    counter: list[LabCounterItem]
    synergy: LabSynergy
    k: float = Field(description="prior strength in games used for the synergy shrinkage")


class BuildPick(BaseModel):
    """One drafted champion; an unknown champion or role returns an empty build, not an error."""

    model_config = ConfigDict(extra="forbid")
    champion: str = Name
    role: str = Field(min_length=1, max_length=20)


class BuildsRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    picks: list[BuildPick] = Field(max_length=10)


class PickBuild(BaseModel):
    champion: str
    role: str
    items: list[str] = Field(description="core items in purchase order, up to 3")
    boots: str | None
    first_item_s: int | None = Field(description="median clock of the first core item, seconds")
    n: int = Field(description="games on this core path")
    win_rate: float | None
    low_data: bool


class BuildsOut(BaseModel):
    builds: list[PickBuild]


# --- Play the plan v2 story frames (D-133) ---


class StoryPlayerFrame(BaseModel):
    t: int
    gold: int
    level: float
    n: int
    items: list[str]
    next_item: str | None
    next_s: int | None


class StoryZone(BaseModel):
    phase: str
    zone: str = Field(description="side-free zone of most kills and deaths in this phase")
    share: float
    n: int
    low_data: bool


class StorySpot(BaseModel):
    phase: str
    x: int
    y: int
    share: float = Field(description="share of the phase's kills and deaths in the top hexes")
    n: int
    low_data: bool


class StorySpike(BaseModel):
    spike: str
    label: str
    t: int
    wp_bump: float | None
    n: int
    low_data: bool


class StoryPlayer(BaseModel):
    team: Literal["ours", "theirs"]
    role: Role
    champion: str
    frames: list[StoryPlayerFrame]
    zones: list[StoryZone]
    spots: list[StorySpot] = Field(default_factory=list)
    spikes: list[StorySpike]
    n: int
    low_data: bool


class TeamPower(BaseModel):
    gold: int
    level: float
    spikes: int


class PowerPoint(BaseModel):
    t: int
    ours: TeamPower
    theirs: TeamPower
    share: float = Field(description="our win chance from the expected gold gap at t (M1), 0-1")


class StoryFramesOut(BaseModel):
    side: Side
    step_s: int
    players: list[StoryPlayer]
    power: list[PowerPoint]


# --- What changed and win paths (D-137) ---


class SeriesPoint(BaseModel):
    patch: str
    value: float | None
    n: int


class ChangeItem(BaseModel):
    kind: str
    label: str
    recent: float
    before: float
    delta: float
    ci_low: float
    ci_high: float
    certainty: Literal["clear", "maybe"]
    n_recent: int
    n_before: int
    low_data: bool
    series: list[SeriesPoint]


class NewPick(BaseModel):
    role: Role
    champion: str
    picks: int
    role_games: int
    low_data: bool


class ChangesOut(BaseModel):
    recent: str | None
    before: str | None
    items: list[ChangeItem]
    new_picks: list[NewPick] = Field(default_factory=list)


class RouteStep(BaseModel):
    t: int
    action: str
    dwp: float
    n: int


class WinRoute(BaseModel):
    key: str
    label: str
    t: int
    overrides: dict[str, float]
    wp_start: float = Field(description="win chance once the route lands (M1 at that state)")
    wp: float = Field(description="win chance after the planner's best line from there")
    steps: list[RouteStep]
    n: int


class WinPathsOut(BaseModel):
    routes: list[WinRoute]
    best: str
    best_basis: str = Field(
        default="", description="how `best` is chosen (win chance once the route lands)"
    )


# --- Ask stratejaiz, engine mode (PQ Q1, D-158) ---

AskStatus = Literal["answered", "clarify", "unknown"]
AskUnit = Literal["pct", "pts", "games", "clock", "gold", "count"]


class AskContext(BaseModel):
    """What the coach has on screen; fills slots the question leaves out (team ids, not names)."""

    model_config = ConfigDict(extra="forbid")
    our_team: str | None = Field(default=None, min_length=1, max_length=20)
    their_team: str | None = Field(default=None, min_length=1, max_length=20)
    side: Side | None = None
    patch: str | None = Field(default=None, max_length=10)
    ours: list[Pick] = Field(default_factory=list, max_length=5)
    theirs: list[Pick] = Field(default_factory=list, max_length=5)
    screen: str | None = Field(default=None, max_length=40)


class AskRequest(BaseModel):
    """One plain-words question plus the on-screen context."""

    model_config = ConfigDict(extra="forbid")
    question: str = Field(min_length=1, max_length=300)
    context: AskContext = Field(default_factory=AskContext)


class AskPart(BaseModel):
    """One piece of an answer: fixed template text, or a number copied from engine facts."""

    kind: Literal["text", "number"]
    text: str = Field(max_length=300)
    value: float | None = None
    unit: AskUnit | None = None
    n: int | None = None
    low_data: bool | None = None


class AskOption(BaseModel):
    """One ranked choice ("Options, not orders")."""

    label: str = Field(max_length=80)
    detail: str = Field(max_length=300)
    n: int | None = None
    low_data: bool | None = None


class AskCite(BaseModel):
    """A link to the screen a number comes from (a hash route such as `#orgs`)."""

    label: str = Field(max_length=80)
    href: str = Field(max_length=80)


class AskOut(BaseModel):
    """The answer: status, the intent and slots read, typed parts, options, cites, suggestions."""

    status: AskStatus
    intent: str | None = Field(description="e.g. team_record; null when unknown")
    slots: dict[str, str] = Field(description="resolved entities, for 'I read this as…'")
    parts: list[AskPart] = Field(max_length=40, description="answered only")
    options: list[AskOption] = Field(max_length=10)
    cites: list[AskCite] = Field(max_length=10)
    suggestions: list[str] = Field(
        max_length=10, description="clarify / unknown: full example questions to click"
    )
    note: str | None = Field(description="e.g. 'Using all data (no patch given)'")
