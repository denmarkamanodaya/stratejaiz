import { useEffect, useMemo, useRef, useState } from "react";
import { StoryRibbon } from "../components/plan/StoryRibbon";
import { StoryStage } from "../components/plan/StoryStage";
import { WinPaths } from "../components/match/StoryUpgrades";
import type { StoryFrames } from "../lib/storyFrames";
import { BriefPage } from "../components/studio/BriefPage";
import { LanesPage } from "../components/studio/LanesPage";
import { ObjectivesPage } from "../components/studio/ObjectivesPage";
import { BuildLabDrawer, type LabTarget } from "../components/match/BuildLab";
import { EvidenceDrawer } from "../components/story/EvidenceDrawer";
import { WinConditions } from "../components/plan/WinConditions";
import { StoryPage } from "../components/studio/StoryPage";
import { BestMoves } from "../components/prep/BestMoves";
import { type Expectation, HabitList } from "../components/prep/HabitList";
import { NowCard } from "../components/prep/NowCard";
import { PlayerRows } from "../components/prep/PlayerRows";
import { TimelineTrack } from "../components/prep/TimelineTrack";
import type { SetupState } from "../components/Setup";
import type { Role } from "../services/api";
import { ApiError, api, type Decision, type GamePlan, type Meta, type Timeline, type Dragons, type Vision, type Fights, type Duels, type Insight, type InsightsOut, type S } from "../services/api";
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
type Page = "brief" | "story" | "lanes" | "objectives";
const PAGES: readonly [Page, string][] = [["brief", "Brief"], ["story", "Game story"], ["lanes", "Lanes & builds"], ["objectives", "Objectives & fights"]];
const PAGE_KEY = "stratejaiz.prep.page";
const readPage = (): Page => {
  try { const v = localStorage.getItem(PAGE_KEY); return PAGES.some(([k]) => k === v) ? (v as Page) : "brief"; } catch { return "brief"; }
};
const savePage = (v: Page) => { try { localStorage.setItem(PAGE_KEY, v); } catch { /* storage unavailable */ } };

/** Phase key for a clock (same cut points as the scrubber bands). */
const phaseAt = (t: number): (typeof PHASE_KEYS)[number] => PHASE_KEYS[Math.max(0, PHASES.findIndex((p) => t >= p.from && t < p.to))] ?? "late";

interface GamePlanProps { meta: Meta; setup: SetupState; onSetup: (s: SetupState) => void }

/** The game plan for a finished draft (D-123, D-143): Play the plan, Brief, Game story, Lanes and
 *  Objectives. Shown on the Stratejaiz plan page; the scout and draft live on Stratejaiz itself. */
export function GamePlanScreen({ meta, setup, onSetup }: GamePlanProps) {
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
  const [dragons, setDragons] = useState<Dragons | null>(null);
  const [fights, setFights] = useState<Fights | null>(null);
  const [duels, setDuels] = useState<Duels | null>(null);
  const [duelScope, setDuelScope] = useState<"all" | "champion">("all");
  const [page, setPage] = useState<Page>(readPage);
  const [story, setStory] = useState<InsightsOut | null>(null);
  const [lab, setLab] = useState<LabTarget | null>(null);
  const reqKey = JSON.stringify(request(setup));
  const draftDone = isComplete(setup.draft);

  // A complete draft becomes the plan's lineups (both comps and our side).
  useEffect(() => {
    if (!draftDone) return;
    const ours = assignRoles(picksOf(setup.draft, "ours"), meta.champions);
    const theirs = assignRoles(picksOf(setup.draft, "theirs"), meta.champions);
    if (JSON.stringify(ours) !== JSON.stringify(setup.ours) || JSON.stringify(theirs) !== JSON.stringify(setup.theirs) || setup.side !== setup.draft.ourSide) {
      onSetup({ ...setup, ours, theirs, side: setup.draft.ourSide });
    }
  }, [draftDone, setup.draft]);

  const [evidence, setEvidence] = useState<{ open: boolean; insight: Insight | null }>({ open: false, insight: null });
  const openInsight = (i: Insight) => setEvidence({ open: true, insight: i });
  const openAll = () => setEvidence({ open: true, insight: null });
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
    if (b.kind === "decision") setPlaying(false);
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
  const goPage = (p: Page) => { setPage(p); savePage(p); };
  const openLab = (champion: string, role: Role, vs: string | null) => setLab({ champion, role, vs });
  const currentBeat = beatI !== null ? plan?.story[beatI] ?? null : null;
  const showCaption = currentBeat !== null && t - currentBeat.t <= CAPTION_S && t >= Math.floor(currentBeat.t / STEP_S) * STEP_S;
  // The scrubber: a sticky dock in Match v1; inside Play the plan on the V2 page (D-141).
  const track = plan && timeline ? (
    <TimelineTrack markers={markers} index={index} playing={playing} onIndex={scrubTo} onPlay={togglePlay}
          top={<StoryRibbon plan={plan} t={t} onSeek={(s) => scrubTo(Math.max(0, Math.min(70, Math.floor(s / STEP_S))))}
            onDecision={(i) => { openStory(); enterBeat(i); }} currentBeat={beatI} />}
          tip={showCaption && currentBeat ? `${clock(currentBeat.t)} · ${captionOf(currentBeat, plan.phases).text}` : undefined}
          controls={
            <span className="story-ctrl">
              <button type="button" className="tog" onClick={() => stepBeat(-1)} aria-label="Previous beat">◀ Prev</button>
              <button type="button" className="tog" onClick={() => stepBeat(1)} aria-label="Next beat">Next ▶</button>
              {[1, 2].map((s) => <button key={s} type="button" className="tog" aria-pressed={speed === s} onClick={() => setSpeed(s)}>{s}×</button>)}
            </span>
          } />
  ) : null;




  const planBody = (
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
                vision={vision}
                decisions onContinue={() => { holdRef.current = 0; setPlaying(true); }}
                track={track}
                onBeat={(i) => { setPlaying(false); enterBeat(i); }} onClose={() => { setPlaying(false); setStoryOpen(false); }} />
            )}
          </div>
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

  return (
    <div className="room">
      {draftDone ? planBody : null}
      <EvidenceDrawer open={evidence.open} insight={evidence.insight} onClose={() => setEvidence({ open: false, insight: null })} title="All plan evidence">
        {plan && <WinConditions plan={plan} />}
      </EvidenceDrawer>
      <BuildLabDrawer target={lab} onClose={() => setLab(null)} />
    </div>
  );
}

export { loadSetup };
