import { type Beat, moveOf, pitOf } from "../../lib/story";
import { flip, type MapGeometry, pointAtDepth } from "../../lib/map";

interface StoryFxProps { beat: Beat | null; geometry: MapGeometry; side: "blue" | "red" }

/** Map overlay for the current beat: planned-move arrow, objective pulse, gank pulse. Fixed places only. */
export function StoryFx({ beat, geometry: g, side }: StoryFxProps) {
  if (!beat) return null;
  const S = g.size;
  const xy = (p: [number, number]) => flip(S, p);
  const key = `${beat.kind}-${beat.t}`;
  if ((beat.kind === "decision" || beat.kind === "line") && beat.action) {
    const m = moveOf(beat.action, g, side);
    if (!m) return null;
    const [x1, y1] = xy(m.from);
    const [x2, y2] = xy(m.to);
    return (
      <g key={key} className="fx">
        <defs><marker id="fx-ah" viewBox="0 0 10 10" refX="7" refY="5" markerWidth="4" markerHeight="4" orient="auto"><path d="M0 0 L10 5 L0 10z" fill="var(--gold)" /></marker></defs>
        <line className="fx-arrow" x1={x1} y1={y1} x2={x2} y2={y2} stroke="var(--gold)" strokeWidth={220} markerEnd="url(#fx-ah)" pathLength={100} />
        <circle className="fx-target" cx={x2} cy={y2} r={900} fill="var(--gold)" fillOpacity={0.22} stroke="var(--gold)" strokeWidth={90} />
      </g>
    );
  }
  if (beat.kind === "objective" || beat.kind === "baron") {
    const pit = beat.kind === "baron" ? "baron" : pitOf(beat.objective);
    if (!pit) return null;
    const [cx, cy] = xy(g.pits[pit]);
    return <g key={key} className="fx"><circle className="fx-pulse" cx={cx} cy={cy} r={700} fill="var(--gold)" fillOpacity={0.2} stroke="var(--gold)" strokeWidth={120} /></g>;
  }
  if ((beat.kind === "gank" || beat.kind === "drop") && beat.lane && beat.lane in g.lanes) {
    const [cx, cy] = xy(pointAtDepth(g.lanes[beat.lane as "top" | "mid" | "bot"], 0.45, side, g.diagonal).p);
    return <g key={key} className="fx"><circle className="fx-pulse them" cx={cx} cy={cy} r={700} fill="var(--them)" fillOpacity={0.18} stroke="var(--them)" strokeWidth={120} /></g>;
  }
  return null;
}
