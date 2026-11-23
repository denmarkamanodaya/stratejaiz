// Play the plan v2 (D-133): SVG overlay in game units drawn inside MapView. Champion tokens at
// the zone where their fights usually happen, a spread halo, spike glows and item chips, objective
// timers on the pits, their gank arrow, and a spotlight that dims everything but the beat's focus.
import { clock, pct } from "../../../lib/format";
import type { MapGeometry, Pt } from "../../../lib/map";
import { svgPt, type StoryFrames } from "../../../lib/storyFrames";
import { useImages } from "../../Icons";

export interface Chip { id: number; key: string; text: string }
export interface ObjClock { pit: "dragon" | "baron"; label: string; at: number; theirs: boolean }

interface StoryMapProps {
  story: StoryFrames; g: MapGeometry; t: number; positions: Map<string, { p: Pt; share: number; lowData: boolean }>;
  follow: string | null; glow: Set<string>; chips: Chip[]; focus: { p: Pt; r: number } | null;
  clocks: ObjClock[]; gank: { from: Pt; to: Pt } | null; onFollow: (key: string) => void;
}

const R = 560; // token radius, game units

/** Tokens, halos, timers, gank arrow and spotlight, in MapView's coordinate space. */
export function StoryMap({ story, g, t, positions, follow, glow, chips, focus, clocks, gank, onFollow }: StoryMapProps) {
  const { champions } = useImages();
  const S = g.size;
  const els: React.ReactNode[] = [];
  for (const c of clocks) {
    const [cx, cy] = svgPt(g, g.pits[c.pit]);
    const left = c.at - t;
    const k = Math.max(0, Math.min(1, 1 - left / 300));
    const r = 640, C = 2 * Math.PI * r;
    els.push(
      <g key={`clk-${c.pit}`} className={`sm-clock${left < 45 ? " hot" : ""}`}>
        <title>{`${c.label} at ~${clock(c.at)}`}</title>
        <circle cx={cx} cy={cy} r={r} className="sm-clock-bg" />
        <circle cx={cx} cy={cy} r={r} fill="none" stroke={c.theirs ? "var(--them)" : "var(--us)"} strokeWidth={left < 45 ? 170 : 110}
          strokeDasharray={`${C * k} ${C}`} transform={`rotate(-90 ${cx} ${cy})`} />
        <text x={cx} y={cy + 120} textAnchor="middle" className="sm-clock-t">{clock(Math.max(0, left))}</text>
        <text x={cx} y={cy + r + 380} textAnchor="middle" className="sm-clock-l">{c.label}</text>
      </g>,
    );
  }
  if (gank) {
    const [x1, y1] = svgPt(g, gank.from), [x2, y2] = svgPt(g, gank.to);
    const mx = (x1 + x2) / 2, my = Math.min(y1, y2) - 1400;
    els.push(
      <g key="gank" className="sm-gank">
        <defs><marker id="sm-ah" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="4" markerHeight="4" orient="auto"><path d="M0 0 L10 5 L0 10z" fill="var(--them)" /></marker></defs>
        <path d={`M${x1},${y1} Q${mx},${my} ${x2},${y2}`} fill="none" stroke="var(--them)" strokeWidth={170} strokeDasharray="420 300" markerEnd="url(#sm-ah)" />
      </g>,
    );
  }
  for (const pl of story.players) {
    const key = `${pl.team}:${pl.role}`;
    const pos = positions.get(key);
    if (!pos) continue;
    const [cx, cy] = svgPt(g, pos.p);
    const side = pl.team === "ours" ? "us" : "them";
    const file = champions[pl.champion]?.square;
    const halo = R * 1.4 + (1 - pos.share) * 1600;
    els.push(
      <g key={key} className={`sm-tok ${side}${follow === key ? " follow" : ""}${glow.has(key) ? " glow" : ""}${pos.lowData ? " low" : ""}`}
        onClick={() => onFollow(key)} role="button" aria-label={`Follow ${pl.champion}`}>
        <title>{`${pl.champion} · ${pl.role}: usual fight zone, ${pct(pos.share)} of kills and deaths${pos.lowData ? " (low data)" : ""}`}</title>
        <circle cx={cx} cy={cy} r={halo} className="sm-halo" />
        <circle cx={cx} cy={cy} r={R + 120} className="sm-ring" />
        <clipPath id={`sm-cp-${key.replace(":", "-")}`}><circle cx={cx} cy={cy} r={R} /></clipPath>
        {file && <image href={`/dd/champion/${file}`} x={cx - R} y={cy - R} width={R * 2} height={R * 2} clipPath={`url(#sm-cp-${key.replace(":", "-")})`} />}
      </g>,
    );
  }
  for (const c of chips) {
    const pos = positions.get(c.key);
    if (!pos) continue;
    const [cx, cy] = svgPt(g, pos.p);
    els.push(<text key={`chip-${c.id}`} x={cx} y={cy - R - 260} textAnchor="middle" className="sm-chip">{c.text}</text>);
  }
  if (focus) {
    const [fx, fy] = svgPt(g, focus.p);
    els.push(
      <g key="spot" className="sm-spot" pointerEvents="none">
        <defs><mask id="sm-mask"><rect x={-500} y={-500} width={S + 1000} height={S + 1000} fill="white" />
          <circle cx={fx} cy={fy} r={focus.r} fill="black" /></mask></defs>
        <rect x={-500} y={-500} width={S + 1000} height={S + 1000} className="sm-scrim" mask="url(#sm-mask)" />
        <circle cx={fx} cy={fy} r={focus.r} className="sm-spot-ring" />
      </g>,
    );
  }
  return <g className="sm">{els}</g>;
}
