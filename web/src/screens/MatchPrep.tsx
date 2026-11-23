import { useEffect, useMemo, useRef, useState } from "react";
import { MapView } from "../components/MapView";
import { BestMoves } from "../components/prep/BestMoves";
import { EvalBar } from "../components/prep/EvalBar";
import { type Expectation, HabitList } from "../components/prep/HabitList";
import { LaneTiles } from "../components/prep/LaneTiles";
import { NowCard } from "../components/prep/NowCard";
import { PlayerRows } from "../components/prep/PlayerRows";
import { TimelineTrack } from "../components/prep/TimelineTrack";
import type { SetupState } from "../components/Setup";
import { ApiError, api, type Decision, type MatchPrep as Prep, type Meta, type Timeline } from "../services/api";
import { emptyDraft } from "../lib/draft";
import { clock } from "../lib/format";
import type { MapGeometry } from "../lib/map";
import { buildMarkers } from "../lib/markers";

const DEBOUNCE_MS = 150;
const STORAGE_KEY = "stratejaiz.prep.v2"; // v2 adds the Draft Board series
const OVERRIDES: Record<string, { label: string; values: Record<string, number> }> = {
  even: { label: "Even game", values: {} },
  ahead: { label: "We are +1,500 gold", values: { gold_diff: 1500 } },
  behind: { label: "We are −1,500 gold", values: { gold_diff: -1500 } },
  dragon_lost: { label: "First dragon lost", values: { dragons_enemy: 1 } },
  dragon_taken: { label: "First dragon taken", values: { dragons_own: 1 } },
};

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

/** Match Prep board (Coach Board, D-97): eval bar | map | Now + options, lanes, players, habits, scrubber. */
export function MatchPrepScreen({ meta, setup }: { meta: Meta; setup: SetupState }) {
  const [timeline, setTimeline] = useState<Timeline | null>(null);
  const [prep, setPrep] = useState<Prep | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [index, setIndex] = useState(6);
  const [playing, setPlaying] = useState(false);
  const [override, setOverride] = useState("even");
  const [overrideT, setOverrideT] = useState<number | null>(null);
  const [layers, setLayers] = useState({ jungler: true, safe: true, threat: false });
  const [decision, setDecision] = useState<Decision | null>(null);
  const [decisionLoading, setDecisionLoading] = useState(false);
  const [decisionError, setDecisionError] = useState<string | null>(null);
  const decisionCache = useRef(new Map<string, Decision>());

  // Setup or override change: wait 150 ms, cancel the stale request, fetch frames (+ the report).
  useEffect(() => {
    const ctrl = new AbortController();
    const values = OVERRIDES[override]?.values ?? {};
    const body = { ...request(setup), override_t: override === "even" ? null : overrideT,
      overrides: override === "even" ? {} : values };
    const timer = window.setTimeout(async () => {
      setLoading(true);
      setError(null);
      try {
        const [tl, report] = await Promise.all([api.timeline(body, ctrl.signal), api.prep(request(setup), ctrl.signal)]);
        setTimeline(tl);
        setPrep(report);
      } catch (e) {
        if (!ctrl.signal.aborted) setError(e instanceof ApiError ? `${e.code}: ${e.message}` : String(e));
      } finally {
        if (!ctrl.signal.aborted) setLoading(false);
      }
    }, DEBOUNCE_MS);
    return () => { window.clearTimeout(timer); ctrl.abort(); };
  }, [setup, override, overrideT]);

  useEffect(() => {
    if (!playing) return;
    const id = window.setInterval(() => setIndex((i) => {
      if (i >= 70) { setPlaying(false); return i; }
      return i + 1;
    }), 1000);
    return () => window.clearInterval(id);
  }, [playing]);

  const t = index * 30;
  // The last decision point at or before t; before the first one, the first one ahead ("coming up").
  const decisionT = useMemo(() => {
    if (!timeline || timeline.decision_points.length === 0) return null;
    const past = timeline.decision_points.filter((d) => d <= t);
    return past.length ? past[past.length - 1]! : timeline.decision_points[0]!;
  }, [timeline, t]);

  // Landing near a decision point: fetch its options once, then serve from the cache.
  useEffect(() => {
    if (decisionT === null || !timeline) { setDecision(null); return; }
    const values = override === "even" || overrideT === null || decisionT < overrideT ? {} : OVERRIDES[override]?.values ?? {};
    const body = { ...request(setup), t: decisionT, override_t: overrideT, overrides: values };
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
  }, [decisionT, timeline, setup, override, overrideT]);

  const frame = timeline?.frames[index];
  const markers = useMemo(() => (timeline ? buildMarkers(timeline) : []), [timeline]);
  const threats = (timeline?.threat_zones[frame?.phase ?? "0-6"] ?? []) as unknown as Hex[];

  return (
    <>
      {error && <div className="error" role="alert">{error}</div>}
      {loading && !timeline && <div className="panel skeleton">Computing 71 frames for this matchup…</div>}
      {timeline && frame && (
        <div className="stack">
          <div className="board">
            <EvalBar wp={frame.wp} />
            <section className="panel">
              <div className="ph">
                <h2>Map · <span className="num">{clock(t)}</span>{loading && <span className="status"> · updating…</span>}</h2>
                <div className="maptools">
                  {LAYERS.map(([k, label, colour]) => (
                    <button key={k} type="button" className="tog" aria-pressed={layers[k]} onClick={() => setLayers({ ...layers, [k]: !layers[k] })}>
                      <span className="dot" style={{ background: colour }} />{label}
                    </button>
                  ))}
                </div>
              </div>
              <div className="mapwrap">
                <MapView geometry={meta.map as unknown as MapGeometry} frame={frame} side={setup.side} layers={layers} threats={threats} />
              </div>
              <div className="maplegend">
                <span>Blue ring: our player</span><span>Red glow: where their jungler is usually seen</span>
                <span>Gold dash: deaths mostly happen past this line</span><span>Map: Riot Data Dragon; positions from match events</span>
              </div>
            </section>
            <div className="side-stack movesp">
            <section className="panel">
              <NowCard frame={frame} markers={markers}>
                <div className="state">
                  <label className="lbl" htmlFor="override">State from {clock(overrideT ?? t)}</label>
                  <select id="override" value={override} onChange={(e) => { setOverride(e.target.value); setOverrideT(t); }}>
                    {Object.entries(OVERRIDES).map(([k, v]) => <option key={k} value={k}>{v.label}</option>)}
                  </select>
                </div>
              </NowCard>
              <BestMoves decision={decision} t={decisionT} now={t} loading={decisionLoading} error={decisionError} />
            </section>
            <section className="panel">
              <div className="ph"><h2>Their habits</h2><span className="lbl">What to expect</span></div>
              <HabitList frame={frame} expectations={timeline.enemy_expectations as unknown as Expectation[]} />
            </section>
            </div>
          </div>
          {prep && (
            <section className="panel">
              <div className="ph"><h2>Lane matchups</h2><span className="lbl">Lane win chance, us vs them</span></div>
              <LaneTiles lanes={prep.lanes} />
              <div className="caveat">Fight windows (we reach more spikes): {prep.spikes.windows.filter((w) => w.kind === "fight")
                .map((w) => `${w.from}–${w.to} min`).join(", ") || "none"}.</div>
            </section>
          )}
          <section className="panel">
            <div className="ph"><h2>Our players · <span className="num">{clock(t)}</span></h2><span className="lbl">Tap a row for detail</span></div>
            <PlayerRows frame={frame} />
          </section>
          <TimelineTrack markers={markers} index={index} playing={playing} onIndex={setIndex} onPlay={() => setPlaying(!playing)} />
        </div>
      )}
    </>
  );
}

export { loadSetup };
