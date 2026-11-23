import { useEffect, useMemo, useRef, useState } from "react";
import { EnemyCards, type Expectation } from "../components/EnemyCards";
import { MapView } from "../components/MapView";
import { Options } from "../components/Options";
import { PlayerCards } from "../components/PlayerCards";
import { Setup, type SetupState } from "../components/Setup";
import { type Marker, TimelineTrack } from "../components/TimelineTrack";
import { ApiError, api, type Decision, type MatchPrep as Prep, type Meta, type Timeline } from "../services/api";
import { emptyDraft } from "../lib/draft";
import { clock, pct, ROLE_LABEL } from "../lib/format";
import type { MapGeometry } from "../lib/map";

const DEBOUNCE_MS = 150;
const STORAGE_KEY = "stratejaiz.prep.v2"; // v2 adds the Draft Board series
const OVERRIDES: Record<string, { label: string; values: Record<string, number> }> = {
  even: { label: "Even game", values: {} },
  ahead: { label: "We are +1,500 gold", values: { gold_diff: 1500 } },
  behind: { label: "We are −1,500 gold", values: { gold_diff: -1500 } },
  dragon_lost: { label: "First dragon lost", values: { dragons_enemy: 1 } },
  dragon_taken: { label: "First dragon taken", values: { dragons_own: 1 } },
};

interface Objective { objective: string; earliest_s: number | null; typical_s: number | null; n: number;
  their_first_take_s: number | null; their_n: number }
interface Spike { team: "ours" | "theirs"; champion: string; spike: string; p50: number }
interface Hex { x: number; y: number; n: number; share: number }

export function defaultSetup(meta: Meta): SetupState {
  const teams = [...meta.teams].sort((a, b) => Number(b.games) - Number(a.games));
  const pick = (i: number) => (["top", "jungle", "mid", "bot", "support"] as const).map((role) => ({
    role, champion: meta.champions[role]?.[i] ?? "",
  }));
  return { ourTeam: String(teams[0]?.team_id ?? ""), theirTeam: String(teams[1]?.team_id ?? ""), side: "blue",
    gameNumber: 1, ours: pick(0), theirs: pick(1), seriesPicks: [], series: [], draft: emptyDraft("blue"), bestOf: 5 };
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

function request(s: SetupState) {
  return { our_team: s.ourTeam, their_team: s.theirTeam, ours: s.ours, theirs: s.theirs, side: s.side,
    game_number: s.gameNumber, series_picks: s.seriesPicks };
}

const SPIKE_LABEL: Record<string, string> = { level_6: "level 6", item_1: "first item", item_2: "second item" };
const OBJ_LABEL: Record<string, string> = { dragon: "Dragon", void_grub: "Void grubs", herald: "Rift Herald", baron: "Baron", tower: "First tower" };

function buildMarkers(tl: Timeline): Marker[] {
  const out: Marker[] = [];
  for (const o of tl.objectives as unknown as Objective[]) {
    if (o.objective !== "tower" && o.earliest_s != null) out.push({ t: o.earliest_s, kind: "obj", label: `${OBJ_LABEL[o.objective] ?? o.objective} window opens` });
  }
  for (const s of tl.spikes.spikes as unknown as Spike[]) {
    if (s.spike === "item_2") continue;
    out.push({ t: s.p50, kind: s.team === "ours" ? "us" : "th",
      label: `${s.team === "ours" ? "Our" : "Their"} ${s.champion} ${SPIKE_LABEL[s.spike] ?? s.spike} (~${clock(s.p50)})` });
  }
  for (const d of tl.decision_points) out.push({ t: d, kind: "dec", label: `Decision point ${clock(d)}` });
  return out;
}

/** The main screen: setup, verdict, map + cards, enemy, scrub timeline, options (approved mock). */
export function MatchPrepScreen({ meta, setup, onSetup }: { meta: Meta; setup: SetupState; onSetup: (s: SetupState) => void }) {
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

  useEffect(() => {
    try { localStorage.setItem(STORAGE_KEY, JSON.stringify(setup)); } catch { /* storage unavailable */ }
  }, [setup]);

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
  const decisionT = useMemo(() => {
    if (!timeline) return null;
    const past = timeline.decision_points.filter((d) => d <= t);
    return past.length ? past[past.length - 1]! : null;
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
  const exportParams = {
    our_team: setup.ourTeam, their_team: setup.theirTeam, side: setup.side,
    ours: setup.ours.map((p) => `${p.role}:${p.champion}`).join(","),
    theirs: setup.theirs.map((p) => `${p.role}:${p.champion}`).join(","),
    game_number: String(setup.gameNumber),
    locked: setup.seriesPicks.flat().join(","),
  };

  return (
    <>
      <Setup meta={meta} value={setup} onChange={onSetup} />
      {error && <div className="error" role="alert">{error}</div>}
      <section className="panel verdict" aria-live="polite">
        <div><h2>Win chance at {clock(t)}</h2><div className="wp num">{frame ? pct(frame.wp.p) : "…"}</div></div>
        <div className="meta">
          {frame?.wp.basis === "similar pro games" ? `Share of the ${frame.wp.n} most similar pro games (from your override) that went on to win`
            : "Even game on this side (state model); comp effects shown per lane"}
          {prep && <><br />Fight windows (we reach more spikes): {prep.spikes.windows.filter((w) => w.kind === "fight")
            .map((w) => `${w.from}–${w.to} min`).join(", ") || "none"}</>}
        </div>
        {prep && (
          <div className="lanes">
            {prep.lanes.map((l) => (
              <span key={l.role} className={`chip ${l.p_win >= 0.53 ? "ok" : l.p_win <= 0.47 ? "bad" : "warn"}`}
                title={`${l.ours} vs ${l.theirs}: ${l.source}`}>
                {ROLE_LABEL[l.role]} {pct(l.p_win)} (n {l.n}){l.low_data ? " · low data" : ""}
              </span>
            ))}
          </div>
        )}
        <div style={{ marginLeft: "auto", display: "flex", gap: 8, alignItems: "center", flexWrap: "wrap" }}>
          <label className="meta" htmlFor="override">State override from {clock(overrideT ?? t)}</label>
          <select id="override" value={override} onChange={(e) => { setOverride(e.target.value); setOverrideT(t); }}>
            {Object.entries(OVERRIDES).map(([k, v]) => <option key={k} value={k}>{v.label}</option>)}
          </select>
          <a className="button" href={api.exportUrl("prep", "md", exportParams)} download="match-prep.md">Export</a>
        </div>
      </section>
      {loading && !timeline && <div className="panel skeleton">Computing 71 frames for this matchup…</div>}
      {timeline && frame && (
        <>
          <section className="main">
            <div className="panel mapbox">
              <h2>Map at <span className="num">{clock(t)}</span>{loading && <span className="status"> · updating…</span>}</h2>
              <MapView geometry={meta.map as unknown as MapGeometry} frame={frame} side={setup.side} layers={layers} threats={threats} />
              <div className="layers">
                {(["jungler", "safe", "threat"] as const).map((k) => (
                  <label key={k}>
                    <input type="checkbox" checked={layers[k]} onChange={(e) => setLayers({ ...layers, [k]: e.target.checked })} />
                    {k === "jungler" ? "Enemy jungler likelihood" : k === "safe" ? "Safe lines" : "Threat zones"}
                  </label>
                ))}
              </div>
              <div className="legend">Map image: Riot Data Dragon. Positions come from match events, not continuous tracking.</div>
            </div>
            <div className="panel">
              <h2>Our players at <span className="num">{clock(t)}</span></h2>
              <PlayerCards frame={frame} />
            </div>
          </section>
          <section className="panel">
            <div className="row"><h2>Opponent at <span className="num">{clock(t)}</span></h2>
              <span className="meta">What their players usually do around this minute</span></div>
            <EnemyCards frame={frame} expectations={timeline.enemy_expectations as unknown as Expectation[]} />
          </section>
          <TimelineTrack markers={markers} index={index} playing={playing} onIndex={setIndex} onPlay={() => setPlaying(!playing)} />
          <Options decision={decision} t={decisionT} loading={decisionLoading} error={decisionError} />
        </>
      )}
    </>
  );
}

export { loadSetup };
