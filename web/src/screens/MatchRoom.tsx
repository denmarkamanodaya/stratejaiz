import { useEffect, useMemo, useRef, useState } from "react";
import { MapView } from "../components/MapView";
import { StoryRibbon } from "../components/plan/StoryRibbon";
import { StoryStage } from "../components/plan/StoryStage";
import { WinPaths } from "../components/match/StoryUpgrades";
import type { StoryFrames } from "../lib/storyFrames";
import { VisionPanel } from "../components/plan/VisionPanel";
import { BriefPage } from "../components/studio/BriefPage";
import { LanesPage } from "../components/studio/LanesPage";
import { ObjectivesPage } from "../components/studio/ObjectivesPage";
import { OpponentPage, ScoutRoster } from "../components/studio/OpponentPage";
import { DraftZone } from "../components/match/DraftZone";
import { BuildLabDrawer, type LabTarget } from "../components/match/BuildLab";
import { ReviewScreen } from "./Review";
import { EvidenceDrawer } from "../components/story/EvidenceDrawer";
import { WinConditions } from "../components/plan/WinConditions";
import { StoryPage } from "../components/studio/StoryPage";
import { BestMoves } from "../components/prep/BestMoves";
import { type Expectation, HabitList } from "../components/prep/HabitList";
import { NowCard } from "../components/prep/NowCard";
import { PlayerRows } from "../components/prep/PlayerRows";
import { TimelineTrack } from "../components/prep/TimelineTrack";
import type { SetupState } from "../components/Setup";
import { InsightStory } from "../components/story/InsightStory";
import type { Role } from "../services/api";
import { N } from "../components/ui/N";
import { ApiError, api, type Decision, type GamePlan, type Meta, type Timeline, type Vision, type Dragons, type Fights, type Duels, type Insight, type InsightsOut, type S } from "../services/api";
import { assignRoles, emptyDraft, isComplete, picksOf } from "../lib/draft";
import { clock, pct } from "../lib/format";
import type { MapGeometry } from "../lib/map";
import { buildMarkers, PHASES } from "../lib/markers";
import type { Phase, Scenario } from "../lib/plan";
import { captionOf } from "../lib/story";

const DEBOUNCE_MS = 150;
const STORAGE_KEY = "stratejaiz.prep.v2"; // v2 adds the Draft Board series
const STEP_S = 30;
const PHASE_KEYS = ["laning", "mid", "late"] as const;
const HOLD_MS = 3200; // Play holds each story beat this long at 1x (D-111)
const STEP_MS = 250; // and moves 30 s of game per 250 ms between beats
const CAPTION_S = 45; // a beat's caption stays up this long after its clock

export function defaultSetup(meta: Meta): SetupState {
  const teams = [...meta.teams].sort((a, b) => Number(b.games) - Number(a.games));
  const pick = (i: number) => (["top", "jungle", "mid", "bot", "support"] as const).map((role) => ({
    role, champion: meta.champions[role]?.[i] ?? "",
  }));
  return { ourTeam: String(teams[0]?.team_id ?? ""), theirTeam: String(teams[1]?.team_id ?? ""), side: "blue",
    gameNumber: 1, ours: pick(0), theirs: pick(1), seriesPicks: [], series: [], draft: emptyDraft("blue"), bestOf: 5,
    orgTeam: String(teams[1]?.team_id ?? ""), draftScope: null };
}

function loadSetup(meta: Meta): SetupState {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    if (raw) return { ...defaultSetup(meta), ...(JSON.parse(raw) as Partial<SetupState>) };
  } catch {
    // storage unavailable or corrupt: start from the defaults
  }
  return defaultSetup(meta);
}

/** Persists the setup for the next visit (per-browser convenience; failures are ignored). */
export function saveSetup(s: SetupState): void {
  try { localStorage.setItem(STORAGE_KEY, JSON.stringify(s)); } catch { /* storage unavailable */ }
}

function request(s: SetupState) {
  return { our_team: s.ourTeam, their_team: s.theirTeam, ours: s.ours, theirs: s.theirs, side: s.side,
    game_number: s.gameNumber, series_picks: s.seriesPicks };
}

interface Hex { x: number; y: number; n: number; share: number }
type Layer = "wards" | "jungler" | "drops" | "fights" | "danger";
const MAP_LAYERS: readonly [Layer, string][] = [["wards", "Their wards"], ["jungler", "Jungler"], ["drops", "Herald drops"], ["fights", "Fights"], ["danger", "Danger"]];
type Page = "brief" | "story" | "lanes" | "objectives";
const PAGES: readonly [Page, string][] = [["brief", "Brief"], ["story", "Game story"], ["lanes", "Lanes & builds"], ["objectives", "Objectives & fights"]];
type Zone = "scout" | "draft" | "plan";
const ZONES: readonly [Zone, string][] = [["scout", "Scout"], ["draft", "Draft"], ["plan", "Game plan"]];
const COLLAPSE_KEY = "stratejaiz.match.collapsed";
const readCollapsed = (): Partial<Record<Zone, boolean>> => {
  try { return JSON.parse(localStorage.getItem(COLLAPSE_KEY) ?? "{}") as Partial<Record<Zone, boolean>>; } catch { return {}; }
};
const PAGE_KEY = "stratejaiz.prep.page";
const readPage = (): Page => {
  try { const v = localStorage.getItem(PAGE_KEY); return PAGES.some(([k]) => k === v) ? (v as Page) : "brief"; } catch { return "brief"; }
};
const savePage = (v: Page) => { try { localStorage.setItem(PAGE_KEY, v); } catch { /* storage unavailable */ } };

/** Phase key for a clock (same cut points as the scrubber bands). */
const phaseAt = (t: number): (typeof PHASE_KEYS)[number] => PHASE_KEYS[Math.max(0, PHASES.findIndex((p) => t >= p.from && t < p.to))] ?? "late";

interface MatchRoomProps {
  meta: Meta; setup: SetupState; onSetup: (s: SetupState) => void;
  mode: "pre" | "post"; onMode: (m: "pre" | "post") => void; zone: Zone | null;
  /** "plan": render only the game plan (Open Match, D-127): no header, zone bar, scout or draft. */
  only?: "plan";
}

/** Match room (D-123): scout, draft and game plan on one page; the plan unlocks when the draft is complete.
 *  Post-game mode holds the review. One context from the Match Bar feeds every zone. */
export function MatchRoomScreen({ meta, setup, onSetup, mode, onMode, zone, only }: MatchRoomProps) {
  const [plan, setPlan] = useState<GamePlan | null>(null);
  const [timeline, setTimeline] = useState<Timeline | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [scenario, setScenario] = useState("plan");
  const [index, setIndex] = useState(12);
  const [playing, setPlaying] = useState(false);
  const [speed, setSpeed] = useState(1);
  const [beatI, setBeatI] = useState<number | null>(null);
  const [storyOpen, setStoryOpen] = useState(false);
  const stageRef = useRef<HTMLDivElement>(null);

  const [vision, setVision] = useState<Vision | null>(null);
  const [wardMode, setWardMode] = useState<"heat" | "diff">("heat");
  const [dragons, setDragons] = useState<Dragons | null>(null);
  const [fights, setFights] = useState<Fights | null>(null);
  const [duels, setDuels] = useState<Duels | null>(null);
  const [duelScope, setDuelScope] = useState<"all" | "champion">("all");
  const [page, setPage] = useState<Page>(readPage);
  const [story, setStory] = useState<InsightsOut | null>(null);
  const [oppStory, setOppStory] = useState<InsightsOut | null>(null);
  const [mostPlayed, setMostPlayed] = useState<Record<string, { champion: string; wins: number; games: number }> | null>(null);
  useEffect(() => {
    const ctrl = new AbortController();
    api.lineup(setup.theirTeam, null, [], ctrl.signal, "played")
      .then((l) => setMostPlayed(Object.fromEntries(l.rows.filter((r) => r.champion).map((r) => [r.role, { champion: r.champion!, wins: r.wins, games: r.games }]))))
      .catch(() => { if (!ctrl.signal.aborted) setMostPlayed(null); });
    return () => ctrl.abort();
  }, [setup.theirTeam]);
  const [collapsed, setCollapsed] = useState(readCollapsed);
  const [forcePlan, setForcePlan] = useState(false);
  const [lab, setLab] = useState<LabTarget | null>(null);
  const [report, setReport] = useState(false);
  const toggleZone = (z: Zone) => setCollapsed((c) => {
    const next = { ...c, [z]: !c[z] };
    try { localStorage.setItem(COLLAPSE_KEY, JSON.stringify(next)); } catch { /* storage unavailable */ }
    return next;
  });
  const reqKey = JSON.stringify(request(setup));
  const draftDone = isComplete(setup.draft);
  const planReady = draftDone || forcePlan;
  const picksIn = picksOf(setup.draft, "ours").length + picksOf(setup.draft, "theirs").length;

  // A complete draft becomes the plan's lineups (both comps and our side).
  useEffect(() => {
    if (!draftDone) return;
    const ours = assignRoles(picksOf(setup.draft, "ours"), meta.champions);
    const theirs = assignRoles(picksOf(setup.draft, "theirs"), meta.champions);
    if (JSON.stringify(ours) !== JSON.stringify(setup.ours) || JSON.stringify(theirs) !== JSON.stringify(setup.theirs) || setup.side !== setup.draft.ourSide) {
      onSetup({ ...setup, ours, theirs, side: setup.draft.ourSide });
    }
  }, [draftDone, setup.draft]);

  // Landing from an old link (#draft, #prep) scrolls to that zone.
  useEffect(() => {
    if (!zone) return;
    window.setTimeout(() => document.getElementById(`zone-${zone}`)?.scrollIntoView({ behavior: "smooth", block: "start" }), 700);
  }, [zone]);
  const [evidence, setEvidence] = useState<{ open: boolean; insight: Insight | null }>({ open: false, insight: null });
  const openInsight = (i: Insight) => setEvidence({ open: true, insight: i });
  const openAll = () => setEvidence({ open: true, insight: null });
  const [mapLayer, setMapLayer] = useState<Layer>("wards");
  const [decision, setDecision] = useState<Decision | null>(null);
  const [decisionLoading, setDecisionLoading] = useState(false);
  const [decisionError, setDecisionError] = useState<string | null>(null);
  const decisionCache = useRef(new Map<string, Decision>());
  const scenarios = useRef<Scenario[]>([]);
  const scen = scenarios.current.find((s) => s.key === scenario);
  const overrideT = scen?.t ?? null;
  const overrides = scen?.overrides ?? {};

  // Win paths (D-137): three routes to a win for these comps, on the Game story page.
  const [winPaths, setWinPaths] = useState<S["WinPathsOut"] | null>(null);
  const [route, setRoute] = useState<string | null>(null);
  useEffect(() => {
    if (!plan) return;
    const ctrl = new AbortController();
    api.winPaths(request(setup), ctrl.signal).then((w) => { setWinPaths(w); setRoute(null); })
      .catch(() => { if (!ctrl.signal.aborted) setWinPaths(null); });
    return () => ctrl.abort();
  }, [plan ? `${setup.ourTeam}|${setup.theirTeam}|${setup.side}` : ""]);

  // Play the plan v2 (D-133): champion frames for the animated story, fetched when the story opens.
  const [storyFrames, setStoryFrames] = useState<StoryFrames | null>(null);
  const storyKey = JSON.stringify([setup.ourTeam, setup.theirTeam, setup.ours, setup.theirs, setup.side]);
  useEffect(() => {
    if (!storyOpen) return;
    const ctrl = new AbortController();
    api.storyFrames(request(setup), ctrl.signal).then(setStoryFrames).catch(() => { if (!ctrl.signal.aborted) setStoryFrames(null); });
    return () => ctrl.abort();
  }, [storyOpen, storyKey]);

  // Setup or scenario change: wait 150 ms, cancel the stale request, fetch the plan and the frames.
  useEffect(() => {
    const ctrl = new AbortController();
    const body = request(setup);
    const timer = window.setTimeout(async () => {
      setLoading(true);
      setError(null);
      try {
        const [gp, tl] = await Promise.all([
          api.plan({ ...body, scenario }, ctrl.signal),
          api.timeline({ ...body, override_t: overrideT, overrides }, ctrl.signal),
        ]);
        scenarios.current = gp.scenarios;
        setPlan(gp);
        setBeatI(null);
        setTimeline(tl);
      } catch (e) {
        if (!ctrl.signal.aborted) setError(e instanceof ApiError ? `${e.code}: ${e.message}` : String(e));
      } finally {
        if (!ctrl.signal.aborted) setLoading(false);
      }
    }, DEBOUNCE_MS);
    return () => { window.clearTimeout(timer); ctrl.abort(); };
    // overrideT and overrides follow `scenario`; listing them would refetch on every render.
  }, [reqKey, scenario]);

  // Their control-ward habits (D-115), oriented to the side they play in this match.
  useEffect(() => {
    const ctrl = new AbortController();
    const theirSide = setup.side === "blue" ? "red" : "blue";
    api.vision(setup.theirTeam, theirSide, ctrl.signal).then(setVision).catch(() => { if (!ctrl.signal.aborted) setVision(null); });
    api.dragons(setup.theirTeam, theirSide, ctrl.signal).then(setDragons).catch(() => { if (!ctrl.signal.aborted) setDragons(null); });
    api.fights(setup.theirTeam, theirSide, ctrl.signal).then(setFights).catch(() => { if (!ctrl.signal.aborted) setFights(null); });
    return () => ctrl.abort();
  }, [setup.theirTeam, setup.side]);

  // Player duels (D-119): each role's players against the role average.
  useEffect(() => {
    const ctrl = new AbortController();
    setDuels(null);
    api.players({ ...request(setup), scope: duelScope }, ctrl.signal).then(setDuels).catch(() => { if (!ctrl.signal.aborted) setDuels(null); });
    return () => ctrl.abort();
  }, [reqKey, duelScope]);

  // Ranked insights (D-122): the scouting story and the plan story.
  useEffect(() => {
    const ctrl = new AbortController();
    setStory(null);
    setOppStory(null);
    api.insights({ ...request(setup), scope: "opponent" }, ctrl.signal).then(setOppStory).catch(() => { if (!ctrl.signal.aborted) setOppStory(null); });
    api.insights({ ...request(setup), scope: "plan" }, ctrl.signal).then(setStory).catch(() => { if (!ctrl.signal.aborted) setStory(null); });
    return () => ctrl.abort();
  }, [reqKey]);

  // Play the plan: advance 30 s per step, stop on each story beat for HOLD_MS (D-111).
  const indexRef = useRef(index);
  const beatRef = useRef<number | null>(null);
  const holdRef = useRef(0);
  indexRef.current = index;
  beatRef.current = beatI;
  useEffect(() => {
    if (!playing || !plan) return;
    const id = window.setInterval(() => {
      if (Date.now() < holdRef.current) return;
      const i = indexRef.current;
      const hi = (i + 1) * STEP_S;
      const next = plan.story.findIndex((b, j) => j > (beatRef.current ?? -1) && b.t < hi);
      if (next >= 0) { enterBeat(next); return; }
      if (i >= 70) { setPlaying(false); return; }
      setIndex(i + 1);
    }, STEP_MS / speed);
    return () => window.clearInterval(id);
  }, [playing, speed, plan]);

  const enterBeat = (i: number) => {
    if (!plan) return;
    const b = plan.story[Math.max(0, Math.min(plan.story.length - 1, i))];
    if (!b) return;
    const j = plan.story.indexOf(b);
    beatRef.current = j;
    setBeatI(j);
    setIndex(Math.min(70, Math.floor(b.t / STEP_S)));
    // Decision moments on the V2 game plan page (D-140): Play pauses until Continue, so the
    // decision never flashes past; other beats hold HOLD_MS.
    holdRef.current = Date.now() + HOLD_MS / speed;
    if (only === "plan" && b.kind === "decision") setPlaying(false);
  };
  const openStory = () => {
    setStoryOpen(true);
    window.setTimeout(() => stageRef.current?.scrollIntoView({ behavior: "smooth", block: "start" }), 0);
  };
  const togglePlay = () => {
    if (playing) { setPlaying(false); return; }
    openStory();
    if (index >= 70) { setIndex(0); beatRef.current = null; setBeatI(null); }
    setPlaying(true);
  };
  const stepBeat = (delta: number) => { openStory(); enterBeat(beatI === null ? 0 : beatI + delta); };
  // Scrubbing by hand: the story resumes from the last beat at or before the new clock.
  const scrubTo = (i: number) => {
    setIndex(i);
    holdRef.current = 0;
    if (!plan) return;
    const last = plan.story.reduce((acc, b, j) => (b.t < (i + 1) * STEP_S ? j : acc), -1);
    beatRef.current = last >= 0 ? last : null;
    setBeatI(last >= 0 ? last : null);
  };

  useEffect(() => {
    if (!storyOpen) return;
    const onKey = (e: KeyboardEvent) => {
      const el = e.target as HTMLElement;
      if (el.closest("input, select, textarea, button")) return;
      if (e.key === " ") { e.preventDefault(); togglePlay(); }
      if (e.key === "ArrowRight") stepBeat(1);
      if (e.key === "ArrowLeft") stepBeat(-1);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  });

  const t = index * STEP_S;
  const decisionT = useMemo(() => {
    if (!timeline || timeline.decision_points.length === 0) return null;
    const past = timeline.decision_points.filter((d) => d <= t);
    return past.length ? past[past.length - 1]! : timeline.decision_points[0]!;
  }, [timeline, t]);

  // Minute detail: options at the last decision point, under the scenario from its clock on.
  useEffect(() => {
    if (decisionT === null || !timeline) { setDecision(null); return; }
    const applied = overrideT !== null && decisionT >= overrideT;
    const body = { ...request(setup), t: decisionT, override_t: overrideT, overrides: applied ? overrides : {} };
    const key = JSON.stringify(body);
    const cached = decisionCache.current.get(key);
    if (cached) { setDecision(cached); setDecisionError(null); return; }
    const ctrl = new AbortController();
    setDecisionLoading(true);
    setDecisionError(null);
    api.decision(body, ctrl.signal)
      .then((d) => { decisionCache.current.set(key, d); setDecision(d); })
      .catch((e) => { if (!ctrl.signal.aborted) setDecisionError(e instanceof ApiError ? e.message : String(e)); })
      .finally(() => { if (!ctrl.signal.aborted) setDecisionLoading(false); });
    return () => ctrl.abort();
  }, [decisionT, timeline, reqKey]);

  const frame = timeline?.frames[index];
  const markers = useMemo(() => (timeline ? buildMarkers(timeline) : []), [timeline]);
  const threats = (timeline?.threat_zones[frame?.phase ?? "0-6"] ?? []) as unknown as Hex[];
  const current = phaseAt(t);
  const jumpTo = (p: Phase) => scrubTo(Math.round(p.decision_s / STEP_S));
  const goPage = (p: Page) => { setPage(p); savePage(p); document.getElementById("zone-plan")?.scrollIntoView({ behavior: "smooth", block: "start" }); };
  const openLab = (champion: string, role: Role, vs: string | null) => setLab({ champion, role, vs });
  const mapLayers = { jungler: mapLayer === "jungler", safe: mapLayer === "danger", threat: mapLayer === "danger" };
  const currentBeat = beatI !== null ? plan?.story[beatI] ?? null : null;
  const showCaption = currentBeat !== null && t - currentBeat.t <= CAPTION_S && t >= Math.floor(currentBeat.t / STEP_S) * STEP_S;
  // The scrubber: a sticky dock in Match v1; inside Play the plan on the V2 page (D-141).
  const track = plan && timeline ? (
    <TimelineTrack markers={markers} index={index} playing={playing} onIndex={scrubTo} onPlay={togglePlay}
          top={<StoryRibbon plan={plan} t={t} onSeek={(s) => scrubTo(Math.max(0, Math.min(70, Math.floor(s / STEP_S))))}
            onDecision={only === "plan" ? (i) => { openStory(); enterBeat(i); } : undefined} currentBeat={beatI} />}
          tip={showCaption && currentBeat ? `${clock(currentBeat.t)} · ${captionOf(currentBeat, plan.phases).text}` : undefined}
          controls={
            <span className="story-ctrl">
              <button type="button" className="tog" onClick={() => stepBeat(-1)} aria-label="Previous beat">◀ Prev</button>
              <button type="button" className="tog" onClick={() => stepBeat(1)} aria-label="Next beat">Next ▶</button>
              {[1, 2].map((s) => <button key={s} type="button" className="tog" aria-pressed={speed === s} onClick={() => setSpeed(s)}>{s}×</button>)}
            </span>
          } />
  ) : null;

  const teamName = (id: string) => String(meta.teams.find((x) => String(x.team_id) === id)?.name ?? id);
  const [ourName, theirName] = [teamName(setup.ourTeam), teamName(setup.theirTeam)];
  const head = (
    <div className="room-head">
      <div>
        <span className="kicker">Match · {mode === "pre" ? "pre-game" : "post-game"}</span>
        <h1 className="room-h1">{ourName} vs {theirName}</h1>
        <p className="room-lead">{mode === "pre"
          ? "Scout, draft and plan on one page. Each zone folds away; the plan unlocks when the draft is complete."
          : "After the game: why it slipped, what we learned about them, and the changed plan for the next game."}</p>
      </div>
      <span className="seg" role="group" aria-label="Mode">
        <button type="button" aria-pressed={mode === "pre"} onClick={() => onMode("pre")}>Pre-game</button>
        <button type="button" aria-pressed={mode === "post"} onClick={() => onMode("post")}>Post-game</button>
      </span>
    </div>
  );
  if (mode === "post") return <div className="room">{head}<ReviewScreen /></div>;

  const jump = (z: Zone) => document.getElementById(`zone-${z}`)?.scrollIntoView({ behavior: "smooth", block: "start" });
  const zoneBox = (z: Zone, step: number, title: string, sub: string, body: React.ReactNode) => (
    <section className="zone" id={`zone-${z}`} aria-labelledby={`zone-${z}-h`}>
      <div className="zone-h">
        <span className="zone-t"><span className="zone-step">{step}</span><h2 id={`zone-${z}-h`}>{title}</h2><span className="meta">{sub}</span></span>
        <button type="button" className="zone-fold" aria-expanded={!collapsed[z]} onClick={() => toggleZone(z)}>{collapsed[z] ? "Show" : "Hide"}</button>
      </div>
      {!collapsed[z] && body}
    </section>
  );
  const ourIn = (role: string) => setup.ours.find((p) => p.role === role)?.champion ?? null;

  const mapNode = plan && timeline && frame ? (
    <>
      <div className="st-row"><h3 className="st-kicker">Their map habits · {plan.phases.find((p) => p.key === current)?.name}</h3><span className="num st-faint">{clock(t)}</span></div>
      <div className="st-pills" role="group" aria-label="Map layer">
        {MAP_LAYERS.map(([k, label]) => <button key={k} type="button" aria-pressed={mapLayer === k} onClick={() => setMapLayer(k)}>{label}</button>)}
      </div>
      <div className="mapwrap st-map">
        <MapView geometry={meta.map as unknown as MapGeometry} frame={frame} side={setup.side} layers={mapLayers} threats={threats} showOurs={false}
          wards={mapLayer === "wards" && vision ? { hexes: vision.phases.find((p) => p.phase === current)?.hexes ?? [], gaps: vision.phases.find((p) => p.phase === current)?.gaps ?? [], mode: wardMode } : null}
          drops={mapLayer === "drops" && dragons ? dragons.herald.points : null}
          fights={mapLayer === "fights" && fights ? fights.hexes : null} />
      </div>
      <p className="st-caption">
        {mapLayer === "wards" && <>{wardMode === "heat" ? "Yellow: where they place control wards this phase." : "Red: they ward more than the league · blue: less."} Dashed blue circles: gaps, spots the league wards and they rarely do.</>}
        {mapLayer === "jungler" && (frame.enemy_jungler ? <>Red glow: where their jungler is usually seen at {clock(t)} ({frame.enemy_jungler.scope}) <N n={frame.enemy_jungler.n} lowData={frame.enemy_jungler.low_data} /></> : <>Their jungler's location is tracked until 15:00; move the timeline earlier.</>)}
        {mapLayer === "drops" && <>White dots: where they released Herald (bigger = more drops).</>}
        {mapLayer === "fights" && <>Purple: where their teamfights happen (brighter = more fights).</>}
        {mapLayer === "danger" && <>Amber: where fights end in deaths this phase · gold dash: deaths mostly happen past this line.</>}
        {" "}Only observed data. Map: Riot Data Dragon.
      </p>
      {mapLayer === "wards" && (
        <>
          <span className="st-pills" role="group" aria-label="Ward view">
            <button type="button" aria-pressed={wardMode === "heat"} onClick={() => setWardMode("heat")}>Where</button>
            <button type="button" aria-pressed={wardMode === "diff"} onClick={() => setWardMode("diff")}>vs league</button>
          </span>
          {vision && <VisionPanel vision={vision} phase={current} />}
        </>
      )}
    </>
  ) : null;

  const scout = (
    <div className="zone-body">
      <InsightStory data={oppStory} onOpen={openInsight} onAll={() => setReport(true)} allLabel="Full scouting report" />
      <ScoutRoster theirs={setup.theirs} duels={duels} mostPlayed={mostPlayed} onLab={(c, r) => openLab(c, r, ourIn(r))} onReport={() => setReport(true)} />
    </div>
  );

  const planBody = !planReady ? (
    <div className="room-locked">
      <b>Complete the draft to see the plan</b>
      <span className="prog" aria-hidden="true"><i style={{ width: `${picksIn * 10}%` }} /></span>
      <span className="meta">{picksIn} of 10 picks · the plan fills in as soon as both comps are in</span>
      <button type="button" className="iconbtn" onClick={() => setForcePlan(true)}
        title="Use the last lineups the plan was built for">Plan with the last lineups ({setup.ours.map((p) => p.champion).filter(Boolean).join(", ")})</button>
    </div>
  ) : (
    <div className="zone-body">
      {error && <div className="error" role="alert">{error}</div>}
      {loading && !plan && <div className="panel skeleton">Building the game plan for this matchup…</div>}
      {plan && timeline && frame && (
        <div className="stack studio">
          <div ref={stageRef} className="gp-stage-anchor">
            {storyOpen && (
              <StoryStage plan={plan} story={storyFrames} frame={frame} t={t} beatI={beatI} showCaption={showCaption}
                geometry={meta.map as unknown as MapGeometry} side={setup.side} threats={threats}
                scenario={scenario} loading={loading} onScenario={setScenario}
                decisions={only === "plan"} onContinue={() => { holdRef.current = 0; setPlaying(true); }}
                track={only === "plan" ? track : undefined}
                onBeat={(i) => { setPlaying(false); enterBeat(i); }} onClose={() => { setPlaying(false); setStoryOpen(false); }} />
            )}
          </div>
          {forcePlan && !draftDone && <p className="note-warn">Planning with the last lineups; finish the draft to plan with the drafted comps.</p>}
          <nav className="st-nav" aria-label="Game plan pages">
            {PAGES.map(([k, label], i) => (
              <button key={k} type="button" aria-current={page === k ? "page" : undefined} onClick={() => goPage(k)}>
                <span className="step">0{i + 1}</span>{label}
              </button>
            ))}
          </nav>
          <div key={page} className="st-enter">
            {page === "brief" && <BriefPage plan={plan} insights={story} onOpen={openInsight} onAll={openAll} onStory={() => goPage("story")} />}
            {page === "story" && <WinPaths data={winPaths} chosen={route} onChoose={setRoute} />}
            {page === "story" && (
              <StoryPage plan={plan} current={current} t={t} scenario={scenario} loading={loading} onPhase={jumpTo} onScenario={setScenario} onPlay={togglePlay}>
                <details className="panel gp-detail st-more-panel">
                  <summary><h2>Minute-by-minute detail · <span className="num">{clock(t)}</span></h2><span className="meta">Win chance {pct(frame.wp.p)} ({frame.wp.basis}{frame.wp.n ? `, n ${frame.wp.n}` : ""})</span></summary>
                  <div className="gp-detail-grid">
                    <section><NowCard frame={frame} markers={markers} /><BestMoves decision={decision} t={decisionT} now={t} loading={decisionLoading} error={decisionError} /></section>
                    <section><div className="ph"><h2>Their habits</h2><span className="lbl">What to expect</span></div>
                      <HabitList frame={frame} expectations={timeline.enemy_expectations as unknown as Expectation[]} /></section>
                  </div>
                  <div className="ph" style={{ marginTop: 14 }}><h2>Our players · <span className="num">{clock(t)}</span></h2><span className="lbl">Tap a row for detail</span></div>
                  <PlayerRows frame={frame} />
                </details>
              </StoryPage>
            )}
            {page === "lanes" && <LanesPage lanes={plan.lanes} duels={duels} scope={duelScope} onScope={setDuelScope}
              onLab={(l) => openLab(l.theirs, l.role as Role, l.ours)} />}
            {page === "objectives" && <ObjectivesPage dragons={dragons} fights={fights} />}
          </div>
        </div>
      )}
    </div>
  );

  const planOnly = only === "plan";
  return (
    <div className="room" style={planReady && !planOnly && !collapsed.plan ? { paddingBottom: 150 } : undefined}>
      {!planOnly && head}
      {!planOnly && <nav className="zonenav" aria-label="Match zones">
        {ZONES.map(([k, label], i) => <a key={k} href={`#zone-${k}`} onClick={(e) => { e.preventDefault(); jump(k); }}>{i + 1} · {label}</a>)}
        <span className="grow" />
        <span className="meta">{picksIn}/10 picks</span>
      </nav>}
      {!planOnly && zoneBox("scout", 1, `Scout ${theirName}`, "ranked findings and who they play", scout)}
      {!planOnly && zoneBox("draft", 2, "Draft", "score, role board with builds, series and bans", <div className="zone-body"><DraftZone meta={meta} setup={setup} onSetup={onSetup} onLab={openLab} /></div>)}
      {planOnly ? (draftDone ? planBody : null) : zoneBox("plan", 3, "Game plan", planReady ? (draftDone ? "live from the draft" : "from the last lineups") : "locked until the draft is complete", planBody)}

      <EvidenceDrawer open={evidence.open} insight={evidence.insight} onClose={() => setEvidence({ open: false, insight: null })} title="All plan evidence">
        {plan && <WinConditions plan={plan} />}
      </EvidenceDrawer>
      <EvidenceDrawer open={report} insight={null} onClose={() => setReport(false)} title={`Full scouting report · ${theirName}`}>
        {plan ? <OpponentPage insights={oppStory} plan={plan} duels={duels} theirs={setup.theirs} onOpen={(i) => { setReport(false); openInsight(i); }} onAll={() => undefined} map={mapNode} />
          : <p className="st-faint">Loading their habits…</p>}
        <ObjectivesPage dragons={dragons} fights={fights} />
      </EvidenceDrawer>
      <BuildLabDrawer target={lab} onClose={() => setLab(null)} />
      {planReady && !planOnly && !collapsed.plan && track}
    </div>
  );
}

export { loadSetup };
