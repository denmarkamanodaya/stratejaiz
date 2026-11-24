// Play the plan v2 (D-133): pure helpers over /v1/match/story-frames. Values come from the engine;
// this file only interpolates between its 30 s frames and places zones on the map.
import type { S } from "../services/api";
import { flip, type MapGeometry, pointAtDepth, type Pt } from "./map";

export type StoryFrames = S["StoryFramesOut"];
export type StoryPlayer = StoryFrames["players"][number];
export type Side = "blue" | "red";

const STEP = 30;
const ROLE_ORDER = ["top", "jungle", "mid", "bot", "support"] as const;
// Phase keyframes (seconds): hold each phase's zone, glide to the next across the boundary.
const PHASE_KEYS: [string, number, number][] = [["0-6", 0, 300], ["6-14", 420, 780], ["14-20", 900, 1140], ["20+", 1260, 2100]];

const lerp = (a: number, b: number, k: number) => a + (b - a) * k;
const ease = (k: number) => (k < 0.5 ? 2 * k * k : 1 - (-2 * k + 2) ** 2 / 2);

/** Frame index pair and blend for a clock; `t` may be fractional while gliding. */
function blend(t: number, last: number): [number, number, number] {
  const c = Math.max(0, Math.min(last * STEP, t));
  const i = Math.min(last, Math.floor(c / STEP));
  const j = Math.min(last, i + 1);
  return [i, j, j === i ? 0 : (c - i * STEP) / STEP];
}

/** Gold and level of one champion at a clock, interpolated between frames. */
export function statsAt(p: StoryPlayer, t: number): { gold: number; level: number } {
  const [i, j, k] = blend(t, p.frames.length - 1);
  const a = p.frames[i]!, b = p.frames[j]!;
  return { gold: Math.round(lerp(a.gold, b.gold, k)), level: lerp(a.level, b.level, k) };
}

/** The frame at or before a clock (items change only on frames). */
export const frameAt = (p: StoryPlayer, t: number) => p.frames[Math.max(0, Math.min(p.frames.length - 1, Math.floor(t / STEP)))]!;

const firstSeen = new WeakMap<StoryPlayer, Map<string, number>>();

/** Items owned at a clock, in the order they were first bought (so slots don't reshuffle). */
export function itemsAt(p: StoryPlayer, t: number): string[] {
  let seen = firstSeen.get(p);
  if (!seen) {
    seen = new Map();
    p.frames.forEach((f, i) => f.items.forEach((it) => { if (!seen!.has(it)) seen!.set(it, i); }));
    firstSeen.set(p, seen);
  }
  const s = seen;
  return [...frameAt(p, t).items].sort((a, b) => (s.get(a) ?? 0) - (s.get(b) ?? 0));
}

/** Our share of team power at a clock (engine power per frame, interpolated). */
export function powerAt(f: StoryFrames, t: number) {
  const [i, j, k] = blend(t, f.power.length - 1);
  const a = f.power[i]!, b = f.power[j]!;
  return { share: lerp(a.share, b.share, k), ours: a.ours, theirs: a.theirs };
}

/** Where a side-free zone sits for one team (`side` = that team's map side), game units. */
export function zonePoint(zone: string, side: Side, g: MapGeometry): Pt {
  const lane = /^(top|mid|bot)_lane$/.exec(zone);
  if (lane) return pointAtDepth(g.lanes[lane[1] as "top" | "mid" | "bot"], 0.44, side, g.diagonal).p;
  const jungle = /^jungle_(top|bot)$/.exec(zone);
  if (jungle) {
    const poly = g.quadrants[`jungle_${side}_${jungle[1]}`];
    if (poly && poly.length) return [poly.reduce((s, p) => s + p[0], 0) / poly.length, poly.reduce((s, p) => s + p[1], 0) / poly.length];
  }
  if (zone === "top_river" || zone === "bot_river") {
    const [cx, cy] = g.pits[zone === "top_river" ? "baron" : "dragon"];
    const [bx, by] = g.bases[side];
    return [cx + (bx - cx) * 0.12, cy + (by - cy) * 0.12];
  }
  const [bx, by] = g.bases[side];
  return [bx + (g.size / 2 - bx) * 0.22, by + (g.size / 2 - by) * 0.22];
}

/** Each champion's map spot at a clock: its phase zone, fanned out so tokens in one zone don't overlap. */
export function positionsAt(f: StoryFrames, t: number, ourSide: Side, g: MapGeometry): Map<string, { p: Pt; share: number; lowData: boolean }> {
  const theirSide: Side = ourSide === "blue" ? "red" : "blue";
  const zoneOf = (pl: StoryPlayer, phase: string) => pl.zones.find((z) => z.phase === phase) ?? pl.zones[pl.zones.length - 1];
  const raw = f.players.map((pl) => {
    const side = pl.team === "ours" ? ourSide : theirSide;
    let from = PHASE_KEYS[0]!, to = PHASE_KEYS[0]!;
    for (let i = 0; i < PHASE_KEYS.length; i++) {
      const [, start, hold] = PHASE_KEYS[i]!;
      if (t >= start) { from = PHASE_KEYS[i]!; to = t > hold && i + 1 < PHASE_KEYS.length ? PHASE_KEYS[i + 1]! : PHASE_KEYS[i]!; }
    }
    // The usual fight spot of each phase (D-137, already on this team's side); the side-free zone
    // is the fallback when a champion has no spot data for that phase.
    const at = (phase: string): { p: Pt; share: number; lowData: boolean } => {
      const s = (pl.spots ?? []).find((x) => x.phase === phase);
      if (s) return { p: [s.x, s.y], share: s.share, lowData: s.low_data };
      const z = zoneOf(pl, phase);
      return z ? { p: zonePoint(z.zone, side, g), share: z.share, lowData: z.low_data } : { p: g.bases[side], share: 0, lowData: true };
    };
    const a = at(from[0]), b = at(to[0]);
    const k = to === from ? 0 : ease(Math.min(1, (t - from[2]) / (to[1] - from[2])));
    const z = k < 0.5 ? a : b;
    return { key: `${pl.team}:${pl.role}`, team: pl.team, role: pl.role, p: [lerp(a.p[0], b.p[0], k), lerp(a.p[1], b.p[1], k)] as Pt, share: z.share, lowData: z.lowData };
  });
  // Fan out champions that land near each other: a small circle per cluster, team-ordered.
  const out = new Map<string, { p: Pt; share: number; lowData: boolean }>();
  const used: { p: Pt; n: number }[] = [];
  const sorted = [...raw].sort((a, b) => (a.team === b.team ? ROLE_ORDER.indexOf(a.role) - ROLE_ORDER.indexOf(b.role) : a.team === "ours" ? -1 : 1));
  for (const r of sorted) {
    const near = used.find((u) => Math.hypot(u.p[0] - r.p[0], u.p[1] - r.p[1]) < 900);
    let p = r.p;
    if (near) { const a = near.n * 1.25; p = [r.p[0] + Math.cos(a) * 820, r.p[1] + Math.sin(a) * 820]; near.n++; }
    else used.push({ p: r.p, n: 1 });
    out.set(r.key, { p, share: r.share, lowData: r.lowData });
  }
  return out;
}

/** Items that complete and spikes that land between two clocks (only moving forward, small steps). */
export function eventsBetween(f: StoryFrames, t0: number, t1: number): { key: string; team: "ours" | "theirs"; champion: string; text: string; spike: boolean }[] {
  if (!(t1 > t0) || t1 - t0 > 60) return [];
  const out: { key: string; team: "ours" | "theirs"; champion: string; text: string; spike: boolean }[] = [];
  for (const pl of f.players) {
    const key = `${pl.team}:${pl.role}`;
    const a = frameAt(pl, t0), b = frameAt(pl, t1);
    if (a !== b) for (const it of b.items) if (!a.items.includes(it)) out.push({ key, team: pl.team, champion: pl.champion, text: `+${it}`, spike: false });
    for (const s of pl.spikes) if (s.t > t0 && s.t <= t1) out.push({ key, team: pl.team, champion: pl.champion, text: s.label, spike: true });
  }
  return out;
}

/** SVG point for a game point. */
export const svgPt = (g: MapGeometry, p: Pt): Pt => flip(g.size, p);
