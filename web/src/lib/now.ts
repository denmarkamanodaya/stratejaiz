// The "Now" card facts: a fixed template filled only from engine numbers (hard rule 3). Pure.
import type { Frame } from "../services/api";
import type { Marker } from "./markers";

export interface NowFacts {
  jungler: { zone: string; p: number; n: number; lowData: boolean } | null;
  safest: { role: string; p: number; n: number; lowData: boolean } | null;
  next: Marker | null;
}

/**
 * What the Now card says at one frame: where their jungler is most often seen, which of our lanes
 * has the lowest gank risk, and the next marker after `t`. Every number comes from the arguments.
 */
export function nowFacts(frame: Frame, markers: Marker[]): NowFacts {
  const top = frame.enemy_jungler?.zones[0];
  const jungler = top && frame.enemy_jungler
    ? { zone: String(top.zone).replaceAll("_", " "), p: Number(top.p), n: frame.enemy_jungler.n, lowData: frame.enemy_jungler.low_data }
    : null;
  const lanes = frame.ours.filter((c) => c.gank_risk && ["top", "mid", "bot"].includes(c.role));
  const low = lanes.reduce<(typeof lanes)[number] | null>((a, c) => (!a || c.gank_risk!.p < a.gank_risk!.p ? c : a), null);
  const safest = low?.gank_risk ? { role: low.role, p: low.gank_risk.p, n: low.gank_risk.n, lowData: low.gank_risk.low_data } : null;
  const next = markers.find((m) => m.t > frame.t) ?? null;
  return { jungler, safest, next };
}
