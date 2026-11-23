import type { Frame } from "../services/api";
import { useImages } from "./Icons";
import { centroid, flip, type MapGeometry, points, pointAtDepth, type Pt, zoneArea } from "../lib/map";

interface Layers { jungler: boolean; safe: boolean; threat: boolean }
interface Hex { x: number; y: number; n: number; share: number }

interface MapViewProps {
  geometry: MapGeometry;
  frame: Frame;
  side: "blue" | "red";
  layers: Layers;
  threats: Hex[];
}

const LANE_OF: Record<string, "top" | "mid" | "bot"> = { top: "top", mid: "mid", bot: "bot", support: "bot" };
const LANING_END_S = 840;

/** Schematic map: jungle quadrants, river, lanes, bases, pits, our markers, safe lines, jungler shading. */
export function MapView({ geometry: g, frame, side, layers, threats }: MapViewProps) {
  const S = g.size;
  const theirSide = side === "blue" ? "red" : "blue";
  const laning = frame.t < LANING_END_S;
  const xy = (p: Pt) => flip(S, p);
  const els: React.ReactNode[] = [];
  const { minimap } = useImages();
  if (minimap) {
    // Data Dragon minimap covers game x -120..14870, y -120..14980 (Riot asset, D-44 / D-95).
    els.push(<image key="minimap" href={`/dd/${minimap}`} x={-120} y={S - 14980} width={14990} height={15100}
      preserveAspectRatio="none" opacity={0.9} />);
  }

  Object.entries(g.quadrants).forEach(([k, poly]) =>
    els.push(<polygon key={`q-${k}`} points={points(S, poly)} fill="var(--map-jungle)" fillOpacity={minimap ? 0 : 1} />));
  if (layers.jungler && frame.enemy_jungler) {
    for (const z of frame.enemy_jungler.zones) {
      const area = zoneArea(String(z.zone), theirSide, g);
      const op = Math.min(0.6, Number(z.p) * 0.9).toFixed(2);
      if (area.poly) els.push(<polygon key={`jz-${z.zone}`} points={points(S, area.poly)} fill="var(--theirs)" fillOpacity={op} />);
      if (area.circle) {
        const [cx, cy] = xy(area.circle);
        els.push(<circle key={`jz-${z.zone}`} cx={cx} cy={cy} r={1300} fill="var(--theirs)" fillOpacity={op} />);
      }
    }
  }
  const [r0, r1] = [xy(g.river[0]!), xy(g.river[1]!)];
  els.push(<line key="river" x1={r0[0]} y1={r0[1]} x2={r1[0]} y2={r1[1]} stroke="var(--map-river)" strokeWidth={1300} strokeLinecap="round" strokeOpacity={minimap ? 0 : 1} />);
  Object.entries(g.lanes).forEach(([k, poly]) =>
    els.push(<polyline key={`l-${k}`} points={points(S, poly)} fill="none" stroke="var(--map-lane)" strokeWidth={650}
      strokeLinejoin="round" strokeLinecap="round" strokeOpacity={minimap ? 0 : 1} />));
  if (!minimap) (["blue", "red"] as const).forEach((b) => {
    const [cx, cy] = xy(g.bases[b]);
    els.push(<circle key={`b-${b}`} cx={cx} cy={cy} r={1500} fill="var(--map-base)" fillOpacity={minimap ? 0 : 1} stroke={b === side ? "var(--ours)" : "var(--theirs)"} strokeWidth={120} />);
  });
  ([["baron", "Baron / grubs pit", 1150], ["dragon", "Dragon pit", -900]] as const).forEach(([k, label, dy]) => {
    const [cx, cy] = xy(g.pits[k]);
    els.push(<circle key={`p-${k}`} cx={cx} cy={cy} r={650} fill="none" stroke="var(--warn)" strokeWidth={120} />);
    els.push(<text key={`pt-${k}`} x={cx} y={cy + dy} fontSize={460} textAnchor="middle" fill={minimap ? "#fff" : "var(--muted)"}
      stroke={minimap ? "#000" : "none"} strokeWidth={60} paintOrder="stroke">{label}</text>);
  });
  if (layers.threat) {
    threats.forEach((h, i) => {
      const [cx, cy] = xy([h.x, h.y]);
      els.push(<circle key={`t-${i}`} cx={cx} cy={cy} r={520} fill="var(--theirs)" fillOpacity={Math.min(0.5, 0.12 + h.share * 3).toFixed(2)} />);
    });
  }
  const marker = (key: string, p: Pt, letter: string) => {
    const [cx, cy] = xy(p);
    els.push(<g key={key}><circle cx={cx} cy={cy} r={420} fill="var(--ours)" stroke="#fff" strokeWidth={70} />
      <text x={cx} y={cy + 150} fontSize={380} fontWeight={700} textAnchor="middle" fill="var(--surface)">{letter}</text></g>);
  };
  for (const card of frame.ours) {
    const lane = LANE_OF[card.role];
    if (card.role === "jungle") {
      const q = g.quadrants[`jungle_${side}_top`];
      if (q) marker("m-jungle", laning ? centroid(q) : pointAtDepth(g.lanes.mid, 0.5, side, g.diagonal).p, "J");
      continue;
    }
    if (!lane) continue;
    // The support stands with the bot laner, so it uses the bot card's depth.
    const anchor = card.role === "support" ? frame.ours.find((c) => c.role === "bot") ?? card : card;
    const depth = anchor.safe_line?.depth ?? card.safe_line?.depth ?? 0.4;
    if (layers.safe && laning && card.safe_line && card.role !== "support") {
      const { p, dir } = pointAtDepth(g.lanes[lane], depth, side, g.diagonal);
      const [nx, ny] = [-dir[1], dir[0]];
      const a = xy([p[0] - nx * 900, p[1] - ny * 900]);
      const b = xy([p[0] + nx * 900, p[1] + ny * 900]);
      els.push(<line key={`s-${card.role}`} x1={a[0]} y1={a[1]} x2={b[0]} y2={b[1]} stroke="var(--theirs)" strokeWidth={140} strokeDasharray="260 180" />);
    }
    const here = laning ? pointAtDepth(g.lanes[lane], Math.max(0.05, depth - 0.06), side, g.diagonal).p
      : pointAtDepth(g.lanes[card.role === "mid" ? "mid" : lane], 0.55, side, g.diagonal).p;
    const offset: Pt = card.role === "support" ? [here[0] + 500, here[1] + 500] : here;
    marker(`m-${card.role}`, offset, card.role === "support" ? "S" : card.role[0]!.toUpperCase());
  }
  return (
    <svg className="map" viewBox={`0 0 ${S} ${S}`} role="img"
      aria-label="Summoner's Rift map with our players, safe lines and enemy jungler likelihood">{els}</svg>
  );
}
