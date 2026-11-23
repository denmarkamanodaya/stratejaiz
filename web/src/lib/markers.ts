// Timeline markers and game phases for the scrubber, built only from engine output. Pure.
import type { Timeline } from "../services/api";
import { clock } from "./format";

/** One marker on the scrubber: an objective window, a power spike or a decision point. */
export interface Marker {
  t: number;
  kind: "th" | "us" | "obj" | "dec";
  label: string;
  /** Objective key for the icon (kind "obj"). */
  objective?: string;
  /** Champion for the portrait (kinds "us" / "th"). */
  champion?: string;
}

/** Game length the scrubber covers, in seconds (71 frames, 30 s apart). */
export const END_S = 2100;
/** Laning ends at 14:00 and late game starts at 26:00 (the engine's phase boundaries). */
export const PHASES = [
  { from: 0, to: 840, label: "Laning 0–14" },
  { from: 840, to: 1560, label: "Mid game 14–26" },
  { from: 1560, to: END_S, label: "Late 26+" },
] as const;
export const LANING_END_S = PHASES[0].to;

interface Objective { objective: string; earliest_s: number | null }
interface Spike { team: "ours" | "theirs"; champion: string; spike: string; p50: number }

export const SPIKE_LABEL: Record<string, string> = { level_6: "level 6", item_1: "first item", item_2: "second item" };
export const OBJ_LABEL: Record<string, string> = {
  dragon: "Dragon", void_grub: "Void grubs", herald: "Rift Herald", baron: "Baron", tower: "First tower",
};

/** Objective windows, our/their level-6 and first-item spikes, and the decision points. */
export function buildMarkers(tl: Timeline): Marker[] {
  const out: Marker[] = [];
  for (const o of tl.objectives as unknown as Objective[]) {
    if (o.objective !== "tower" && o.earliest_s != null) {
      out.push({ t: o.earliest_s, kind: "obj", objective: o.objective, label: `${OBJ_LABEL[o.objective] ?? o.objective} window opens` });
    }
  }
  for (const s of tl.spikes.spikes as unknown as Spike[]) {
    if (s.spike === "item_2") continue;
    out.push({ t: s.p50, kind: s.team === "ours" ? "us" : "th", champion: s.champion,
      label: `${s.team === "ours" ? "Our" : "Their"} ${s.champion} ${SPIKE_LABEL[s.spike] ?? s.spike} (~${clock(s.p50)})` });
  }
  for (const d of tl.decision_points) out.push({ t: d, kind: "dec", label: `Decision point ${clock(d)}` });
  return out.sort((a, b) => a.t - b.t);
}

/** The marker nearest to `t` within `window` seconds, or null. */
export function nearestMarker(markers: Marker[], t: number, window = 30): Marker | null {
  let best: Marker | null = null;
  for (const m of markers) {
    if (Math.abs(m.t - t) <= window && (!best || Math.abs(m.t - t) < Math.abs(best.t - t))) best = m;
  }
  return best;
}

/** Share of the track one marker button needs (22 px on a ~1,100 px track) before neighbours overlap. */
export const MARKER_GAP = 0.024;

/** Markers close enough to share one button; `first` sets its position and icon. */
export interface MarkerCluster { first: Marker; members: Marker[] }

/**
 * Groups markers (in time order) whose buttons would overlap: a marker joins the current cluster
 * while it sits less than `gap` of the track after the cluster's first marker.
 */
export function clusterMarkers(markers: Marker[], gap = MARKER_GAP): MarkerCluster[] {
  const out: MarkerCluster[] = [];
  for (const m of [...markers].sort((a, b) => a.t - b.t)) {
    const last = out[out.length - 1];
    if (last && (m.t - last.first.t) / END_S < gap) last.members.push(m);
    else out.push({ first: m, members: [m] });
  }
  return out;
}
