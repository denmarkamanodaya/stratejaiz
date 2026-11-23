import { useEffect, useMemo, useRef, useState } from "react";
import { MapView } from "../components/MapView";
import { IfThenCards } from "../components/plan/IfThenCards";
import { LaneRows } from "../components/plan/LaneRows";
import { PhaseColumns } from "../components/plan/PhaseColumns";
import { PrepLegend } from "../components/plan/PrepLegend";
import { StoryRibbon } from "../components/plan/StoryRibbon";
import { StoryStage } from "../components/plan/StoryStage";
import { VisionPanel } from "../components/plan/VisionPanel";
import { DragonsPanel } from "../components/plan/DragonsPanel";
import { BaronFightsPanel } from "../components/plan/BaronFightsPanel";
import { WinConditions } from "../components/plan/WinConditions";
import { BestMoves } from "../components/prep/BestMoves";
import { type Expectation, HabitList } from "../components/prep/HabitList";
import { NowCard } from "../components/prep/NowCard";
import { PlayerRows } from "../components/prep/PlayerRows";
import { TimelineTrack } from "../components/prep/TimelineTrack";
import type { SetupState } from "../components/Setup";
import { N } from "../components/ui/N";
import { ApiError, api, type Decision, type GamePlan, type Meta, type Timeline, type Vision, type Dragons, type Fights } from "../services/api";
import { emptyDraft } from "../lib/draft";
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
const LAYERS = [["jungler", "Their jungler", "var(--them)"], ["safe", "Safe lines", "var(--gold)"], ["threat", "Threat zones", "var(--warn)"]] as const;

/** Phase key for a clock (same cut points as the scrubber bands). */
const phaseAt = (t: number): (typeof PHASE_KEYS)[number] => PHASE_KEYS[Math.max(0, PHASES.findIndex((p) => t >= p.from && t < p.to))] ?? "late";

/** Match Prep as a game sheet (D-110): win conditions, phase plan, lanes, if/then; what-if + map rail; floating scrubber. */
export function MatchPrepScreen({ meta, setup }: { meta: Meta; setup: SetupState }) {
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
  const [layers, setLayers] = useState({ jungler: true, safe: true, threat: true });
  const [vision, setVision] = useState<Vision | null>(null);
  const [showWards, setShowWards] = useState(true);
  const [wardMode, setWardMode] = useState<"heat" | "diff">("heat");
  const [dragons, setDragons] = useState<Dragons | null>(null);
  const [showDrops, setShowDrops] = useState(false);
  const [fights, setFights] = useState<Fights | null>(null);
  const [showFights, setShowFights] = useState(false);
  const [decision, setDecision] = useState<Decision | null>(null);
  const [decisionLoading, setDecisionLoading] = useState(false);
  const [decisionError, setDecisionError] = useState<string | null>(null);
  const decisionCache = useRef(new Map<string, Decision>());
  const scenarios = useRef<Scenario[]>([]);
  const scen = scenarios.current.find((s) => s.key === scenario);
  const overrideT = scen?.t ?? null;
  const overrides = scen?.overrides ?? {};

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
  }, [setup, scenario]);

  // Their control-ward habits (D-115), oriented to the side they play in this match.
  useEffect(() => {
    const ctrl = new AbortController();
    const theirSide = setup.side === "blue" ? "red" : "blue";
    api.vision(setup.theirTeam, theirSide, ctrl.signal).then(setVision).catch(() => { if (!ctrl.signal.aborted) setVision(null); });
    api.dragons(setup.theirTeam, theirSide, ctrl.signal).then(setDragons).catch(() => { if (!ctrl.signal.aborted) setDragons(null); });
    api.fights(setup.theirTeam, theirSide, ctrl.signal).then(setFights).catch(() => { if (!ctrl.signal.aborted) setFights(null); });
    return () => ctrl.abort();
  }, [setup.theirTeam, setup.side]);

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
    holdRef.current = Date.now() + HOLD_MS / speed;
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
  }, [decisionT, timeline, setup]);

  const frame = timeline?.frames[index];
  const markers = useMemo(() => (timeline ? buildMarkers(timeline) : []), [timeline]);
  const threats = (timeline?.threat_zones[frame?.phase ?? "0-6"] ?? []) as unknown as Hex[];
  const current = phaseAt(t);
  const jumpTo = (p: Phase) => scrubTo(Math.round(p.decision_s / STEP_S));
  const currentBeat = beatI !== null ? plan?.story[beatI] ?? null : null;
  const showCaption = currentBeat !== null && t - currentBeat.t <= CAPTION_S && t >= Math.floor(currentBeat.t / STEP_S) * STEP_S;

  return (
    <>
      {error && <div className="error" role="alert">{error}</div>}
      {loading && !plan && <div className="panel skeleton">Building the game plan for this matchup…</div>}
      {plan && timeline && frame && (
        <div className="stack">
          <div ref={stageRef} className="gp-stage-anchor">
            {storyOpen && (
              <StoryStage plan={plan} frame={frame} t={t} beatI={beatI} showCaption={showCaption}
                geometry={meta.map as unknown as MapGeometry} side={setup.side} threats={threats}
                onBeat={(i) => { setPlaying(false); enterBeat(i); }} onClose={() => { setPlaying(false); setStoryOpen(false); }} />
            )}
          </div>
          <div className="gp">
            <div className="gp-main">
              <WinConditions plan={plan} />
              <PhaseColumns phases={plan.phases} current={current} onSelect={jumpTo} />
              {dragons && <DragonsPanel data={dragons} />}
              {fights && <BaronFightsPanel data={fights} />}
              <LaneRows lanes={plan.lanes} />
              <IfThenCards cards={plan.if_then} />
            </div>
            <aside className="gp-rail" aria-label="What-if and map">
              <section className="panel">
                <div className="ph"><h2>What if</h2>{loading && <span className="status">updating…</span>}</div>
                <div className="gp-scen" role="group" aria-label="Scenario">
                  {plan.scenarios.map((s) => (
                    <button key={s.key} type="button" aria-pressed={s.key === scenario} onClick={() => setScenario(s.key)}>{s.label}</button>
                  ))}
                </div>
                {scenario !== "plan" && <div className="caveat">The phase plan, options and win chance now start from this state ({clock(overrideT ?? 0)} on).</div>}
              </section>
              <section className="panel">
                <div className="ph">
                  <h2>Map · <span className="num">{clock(t)}</span></h2>
                  <div className="maptools" role="group" aria-label="Map phase">
                    {plan.phases.map((p) => (
                      <button key={p.key} type="button" className="tog" aria-pressed={p.key === current} onClick={() => jumpTo(p)}>{p.name}</button>
                    ))}
                  </div>
                </div>
                <div className="mapwrap gp-map">
                  <MapView geometry={meta.map as unknown as MapGeometry} frame={frame} side={setup.side} layers={layers} threats={threats} showOurs={false}
                    wards={showWards && vision ? { hexes: vision.phases.find((p) => p.phase === current)?.hexes ?? [], gaps: vision.phases.find((p) => p.phase === current)?.gaps ?? [], mode: wardMode } : null}
                    drops={showDrops && dragons ? dragons.herald.points : null}
                    fights={showFights && fights ? fights.hexes : null} />
                </div>
                <div className="maptools" style={{ marginTop: 8 }}>
                  {LAYERS.map(([k, label, colour]) => (
                    <button key={k} type="button" className="tog" aria-pressed={layers[k]} onClick={() => setLayers({ ...layers, [k]: !layers[k] })}>
                      <span className="dot" style={{ background: colour }} />{label}
                    </button>
                  ))}
                  <button type="button" className="tog" aria-pressed={showWards} onClick={() => setShowWards(!showWards)}>
                    <span className="dot" style={{ background: "var(--ward)" }} />Their wards
                  </button>
                  <button type="button" className="tog" aria-pressed={showFights} onClick={() => setShowFights(!showFights)}>
                    <span className="dot" style={{ background: "var(--baron)" }} />Fight areas
                  </button>
                  <button type="button" className="tog" aria-pressed={showDrops} onClick={() => setShowDrops(!showDrops)}>
                    <span className="dot" style={{ background: "var(--fg)" }} />Herald drops
                  </button>
                  {showWards && (
                    <span className="seg" role="group" aria-label="Ward view">
                      <button type="button" aria-pressed={wardMode === "heat"} onClick={() => setWardMode("heat")}>Where</button>
                      <button type="button" aria-pressed={wardMode === "diff"} onClick={() => setWardMode("diff")}>vs league</button>
                    </span>
                  )}
                </div>
                <div className="maplegend">
                  {frame.enemy_jungler
                    ? <span>Red glow: where their jungler is usually seen at {clock(t)} ({frame.enemy_jungler.scope}) <N n={frame.enemy_jungler.n} lowData={frame.enemy_jungler.low_data} /></span>
                    : <span>Their jungler's location is tracked until 15:00.</span>}
                  <span>Amber: where fights end in deaths this phase</span><span>Gold dash: deaths mostly happen past this line</span>
                  {showWards && (wardMode === "heat"
                    ? <span>Yellow hexes: where they place control wards this phase{vision ? ` (${vision.phases.find((p) => p.phase === current)?.team?.wards ?? 0} wards)` : ""}</span>
                    : <span>Red: they ward more than the league · blue: less</span>)}
                  {showWards && <span>Hatched blue circle: a gap, a spot the league wards that they rarely do</span>}
                  {showDrops && <span>White dots: where they released Herald (bigger = more drops)</span>}
                  {showFights && <span>Purple hexes: where their teamfights happen (brighter = more fights)</span>}
                  <span>Only observed data: no guessed player positions. Map: Riot Data Dragon.</span>
                </div>
                {vision && showWards && <VisionPanel vision={vision} phase={current} />}
              </section>
            </aside>
          </div>
          <details className="panel gp-detail">
            <summary><h2>Minute-by-minute detail · <span className="num">{clock(t)}</span></h2><span className="meta">Win chance {pct(frame.wp.p)} ({frame.wp.basis}{frame.wp.n ? `, n ${frame.wp.n}` : ""})</span></summary>
            <div className="gp-detail-grid">
              <section><NowCard frame={frame} markers={markers} /><BestMoves decision={decision} t={decisionT} now={t} loading={decisionLoading} error={decisionError} /></section>
              <section><div className="ph"><h2>Their habits</h2><span className="lbl">What to expect</span></div>
                <HabitList frame={frame} expectations={timeline.enemy_expectations as unknown as Expectation[]} /></section>
            </div>
            <div className="ph" style={{ marginTop: 14 }}><h2>Our players · <span className="num">{clock(t)}</span></h2><span className="lbl">Tap a row for detail</span></div>
            <PlayerRows frame={frame} />
          </details>
          <PrepLegend />
          <TimelineTrack markers={markers} index={index} playing={playing} onIndex={scrubTo} onPlay={togglePlay}
            top={<StoryRibbon plan={plan} t={t} onSeek={(s) => scrubTo(Math.max(0, Math.min(70, Math.floor(s / STEP_S))))} />}
            tip={showCaption && currentBeat ? `${clock(currentBeat.t)} · ${captionOf(currentBeat, plan.phases).text}` : undefined}
            controls={
              <span className="story-ctrl">
                <button type="button" className="tog" onClick={() => stepBeat(-1)} aria-label="Previous beat">◀ Prev</button>
                <button type="button" className="tog" onClick={() => stepBeat(1)} aria-label="Next beat">Next ▶</button>
                {[1, 2].map((s) => <button key={s} type="button" className="tog" aria-pressed={speed === s} onClick={() => setSpeed(s)}>{s}×</button>)}
              </span>
            } />
        </div>
      )}
    </>
  );
}

export { loadSetup };
