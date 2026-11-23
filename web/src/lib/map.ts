// Map geometry helpers for the schematic SVG. Geometry comes from /v1/meta (model/zones.py).
export type Pt = [number, number];

export interface MapGeometry {
  size: number;
  lanes: Record<"top" | "mid" | "bot", Pt[]>;
  quadrants: Record<string, Pt[]>;
  river: Pt[];
  bases: Record<"blue" | "red", Pt>;
  pits: Record<"baron" | "dragon", Pt>;
  diagonal: number;
}

/** SVG y grows downward; game y grows upward. */
export const flip = (size: number, [x, y]: Pt): Pt => [x, size - y];

export const points = (size: number, poly: Pt[]): string => poly.map((p) => flip(size, p).join(",")).join(" ");

/**
 * Point on a lane at a given depth toward the enemy base (0 = own fountain, 1 = theirs).
 * Depth is (x + y) / diagonal from the blue corner, the same measure as the engine's safe line.
 */
export function pointAtDepth(lane: Pt[], depth: number, side: "blue" | "red", diagonal: number): { p: Pt; dir: Pt } {
  const target = (side === "blue" ? depth : 1 - depth) * diagonal;
  for (let i = 1; i < lane.length; i++) {
    const a = lane[i - 1]!;
    const b = lane[i]!;
    const sa = a[0] + a[1];
    const sb = b[0] + b[1];
    if ((target >= sa && target <= sb) || i === lane.length - 1) {
      const f = sb === sa ? 0 : Math.min(1, Math.max(0, (target - sa) / (sb - sa)));
      const len = Math.hypot(b[0] - a[0], b[1] - a[1]) || 1;
      return { p: [a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f], dir: [(b[0] - a[0]) / len, (b[1] - a[1]) / len] };
    }
    if (target < sa) {
      const len = Math.hypot(b[0] - a[0], b[1] - a[1]) || 1;
      return { p: a, dir: [(b[0] - a[0]) / len, (b[1] - a[1]) / len] };
    }
  }
  const last = lane[lane.length - 1]!;
  return { p: last, dir: [1, 0] };
}

export const centroid = (poly: Pt[]): Pt => {
  const n = poly.length || 1;
  return [poly.reduce((s, p) => s + p[0], 0) / n, poly.reduce((s, p) => s + p[1], 0) / n];
};

/** Map a side-relative zone name (from the jungler priors) to a drawable area. */
export function zoneArea(zone: string, theirSide: "blue" | "red", g: MapGeometry): { poly?: Pt[]; circle?: Pt } {
  const ourSide = theirSide === "blue" ? "red" : "blue";
  const jungle = /^(own|enemy)_jungle_(top|bot)$/.exec(zone);
  if (jungle) {
    const side = jungle[1] === "own" ? theirSide : ourSide;
    const poly = g.quadrants[`jungle_${side}_${jungle[2]}`];
    return poly ? { poly } : {};
  }
  const [r0, r1] = [g.river[0]!, g.river[1]!];
  if (zone === "top_river") return { circle: [r0[0] + (r1[0] - r0[0]) * 0.27, r0[1] + (r1[1] - r0[1]) * 0.27] };
  if (zone === "bot_river") return { circle: [r0[0] + (r1[0] - r0[0]) * 0.73, r0[1] + (r1[1] - r0[1]) * 0.73] };
  return {};
}
