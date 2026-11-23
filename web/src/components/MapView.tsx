import type { Frame } from "../services/api";
import { pct } from "../lib/format";
import { centroid, flip, type MapGeometry, points, pointAtDepth, type Pt, zoneArea } from "../lib/map";
import { LANING_END_S } from "../lib/markers";
import { useImages } from "./Icons";

interface Layers { jungler: boolean; safe: boolean; threat: boolean }
interface Hex { x: number; y: number; n: number; share: number }

interface MapViewProps {
  geometry: MapGeometry; frame: Frame; side: "blue" | "red"; layers: Layers; threats: Hex[];
  /** Draw our players' rule-placed portraits (off on the Game plan map: they are not observed data). */
  showOurs?: boolean;
  /** Their control-ward hexes (D-115): heat of their wards, or their share minus the league's. */
  wards?: { hexes: { x: number; y: number; share: number; league_share: number }[]; gaps: { x: number; y: number }[]; mode: "heat" | "diff" } | null;
  /** Where they released Herald (D-116): 500-unit hex centres with drop counts. */
  drops?: { x: number; y: number; drops: number }[] | null;
  /** Where their teamfights happen (D-117): 500-unit hex centres with fight counts. */
  fights?: { x: number; y: number; fights: number }[] | null;
  /** Extra SVG drawn on top, in game coordinates (story overlay, D-111). */
  children?: React.ReactNode;
}

const LANE_OF: Record<string, "top" | "mid" | "bot"> = { top: "top", mid: "mid", bot: "bot", support: "bot" };
const PORTRAIT_R = 520;
const WARD_HEX = 289; // 500-unit pointy-top hexes, as binned by the engine (stats/maps.py)

/** Dimmed Summoner's Rift minimap with our portraits, gold safe lines, their jungler's red glow and threat zones. */
export function MapView({ geometry: g, frame, side, layers, threats, showOurs = true, wards = null, drops = null, fights = null, children }: MapViewProps) {
  const S = g.size;
  const { minimap, champions } = useImages();
  const theirSide = side === "blue" ? "red" : "blue";
  const laning = frame.t < LANING_END_S;
  const xy = (p: Pt) => flip(S, p);
  const els: React.ReactNode[] = [];

  if (minimap) {
    // Data Dragon minimap covers game x -120..14870, y -120..14980 (Riot asset, D-95).
    els.push(<image key="minimap" className="minimap" href={`/dd/${minimap}`} x={-120} y={S - 14980} width={14990} height={15100} preserveAspectRatio="none" />);
  }
  if (layers.jungler && frame.enemy_jungler) {
    const zones = frame.enemy_jungler.zones;
    zones.forEach((z, i) => {
      const area = zoneArea(String(z.zone), theirSide, g);
      const c = area.circle ?? (area.poly ? centroid(area.poly) : null);
      if (!c) return;
      const p = Number(z.p);
      const [cx, cy] = xy(c);
      if (area.poly) els.push(<polygon key={`jz-${z.zone}`} points={points(S, area.poly)} fill="var(--them)" fillOpacity={Math.min(0.35, p * 0.6)} />);
      els.push(<circle key={`jg-${z.zone}`} cx={cx} cy={cy} r={600 + p * 3300} fill="var(--them)" fillOpacity={Math.min(0.55, 0.08 + p)} />);
      if (i === 0) {
        els.push(<text key="jg-top" x={cx} y={cy + 200} textAnchor="middle" fontSize={560} fontWeight={700} fill="var(--on-scrim)"
          fontFamily="Barlow Condensed, sans-serif">{pct(p)}</text>);
      }
    });
  }
  if (layers.threat) {
    threats.forEach((h, i) => {
      const [cx, cy] = xy([h.x, h.y]);
      els.push(<circle key={`t-${i}`} cx={cx} cy={cy} r={520} fill="var(--warn)" fillOpacity={Math.min(0.55, 0.15 + h.share * 3)} />);
    });
  }
  if (wards && wards.hexes.length) {
    const hex = (cx: number, cy: number) => Array.from({ length: 6 }, (_, i) => {
      const a = (Math.PI / 180) * (60 * i - 30);
      return `${(cx + WARD_HEX * Math.cos(a)).toFixed(0)},${(cy + WARD_HEX * Math.sin(a)).toFixed(0)}`;
    }).join(" ");
    if (wards.mode === "heat") {
      const max = Math.max(...wards.hexes.map((h) => h.share));
      wards.hexes.forEach((h, i) => {
        const f = max ? h.share / max : 0;
        if (f < 0.08) return;
        const [cx, cy] = xy([h.x, h.y]);
        els.push(<polygon key={`w-${i}`} points={hex(cx, cy)} fill="var(--ward)" fillOpacity={0.1 + f * 0.7} />);
      });
    } else {
      const max = Math.max(...wards.hexes.map((h) => Math.abs(h.share - h.league_share)));
      wards.hexes.forEach((h, i) => {
        const d = max ? (h.share - h.league_share) / max : 0;
        if (Math.abs(d) < 0.15) return;
        const [cx, cy] = xy([h.x, h.y]);
        els.push(<polygon key={`w-${i}`} points={hex(cx, cy)} fill={d > 0 ? "var(--them)" : "var(--us)"} fillOpacity={0.12 + Math.abs(d) * 0.6} />);
      });
    }
  }
  if (wards && wards.gaps.length) {
    els.push(<defs key="gap-defs"><pattern id="gap-hatch" width={220} height={220} patternUnits="userSpaceOnUse" patternTransform="rotate(45)">
      <line x1={0} y1={0} x2={0} y2={220} stroke="var(--us)" strokeWidth={70} /></pattern></defs>);
    wards.gaps.forEach((gp, i) => {
      const [cx, cy] = xy([gp.x, gp.y]);
      els.push(<circle key={`gap-${i}`} cx={cx} cy={cy} r={700} fill="url(#gap-hatch)" stroke="var(--us)" strokeWidth={60} strokeDasharray="120 90" />);
    });
  }
  if (fights && fights.length) {
    const max = Math.max(...fights.map((f) => f.fights));
    fights.forEach((f, i) => {
      const k = f.fights / max;
      if (k < 0.1) return;
      const [cx, cy] = xy([f.x, f.y]);
      els.push(<polygon key={`fh-${i}`} points={Array.from({ length: 6 }, (_, j) => {
        const a = (Math.PI / 180) * (60 * j - 30);
        return `${(cx + WARD_HEX * Math.cos(a)).toFixed(0)},${(cy + WARD_HEX * Math.sin(a)).toFixed(0)}`;
      }).join(" ")} fill="var(--baron)" fillOpacity={0.12 + k * 0.6} />);
    });
  }
  if (drops && drops.length) {
    const max = Math.max(...drops.map((d) => d.drops));
    drops.forEach((d, i) => {
      const [cx, cy] = xy([d.x, d.y]);
      els.push(<circle key={`hd-${i}`} cx={cx} cy={cy} r={180 + (d.drops / max) * 260} fill="var(--fg)" fillOpacity={0.85} stroke="var(--panel)" strokeWidth={50} />);
    });
  }
  (["baron", "dragon"] as const).forEach((k) => {
    const [cx, cy] = xy(g.pits[k]);
    els.push(<circle key={`p-${k}`} cx={cx} cy={cy} r={560} fill="none" stroke="var(--gold)" strokeWidth={90} strokeOpacity={0.7} />);
  });
  const pins: React.ReactNode[] = [];
  const portrait = (key: string, p: Pt, champion: string) => {
    const [cx, cy] = xy(p);
    const file = champions[champion]?.square;
    pins.push(
      <g key={key}>
        <title>{champion}</title>
        <circle cx={cx} cy={cy} r={PORTRAIT_R + 110} fill="var(--panel)" stroke="var(--us)" strokeWidth={150} />
        <clipPath id={`cp-${key}`}><circle cx={cx} cy={cy} r={PORTRAIT_R} /></clipPath>
        {file ? <image href={`/dd/champion/${file}`} x={cx - PORTRAIT_R} y={cy - PORTRAIT_R} width={PORTRAIT_R * 2} height={PORTRAIT_R * 2} clipPath={`url(#cp-${key})`} />
          : <text x={cx} y={cy + 160} fontSize={420} textAnchor="middle" fill="var(--fg)">{champion.slice(0, 2)}</text>}
      </g>,
    );
  };
  const placed: React.ReactNode[] = [];
  for (const card of frame.ours) {
    const lane = LANE_OF[card.role];
    if (card.role === "jungle") {
      const q = g.quadrants[`jungle_${side}_top`];
      if (q && showOurs) portrait("m-jungle", laning ? centroid(q) : pointAtDepth(g.lanes.mid, 0.5, side, g.diagonal).p, card.champion);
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
      placed.push(<line key={`s-${card.role}`} x1={a[0]} y1={a[1]} x2={b[0]} y2={b[1]} stroke="var(--gold)" strokeWidth={150} strokeDasharray="300 220" />);
    }
    const here = laning ? pointAtDepth(g.lanes[lane], Math.max(0.05, depth - 0.06), side, g.diagonal).p
      : pointAtDepth(g.lanes[card.role === "mid" ? "mid" : lane], 0.55, side, g.diagonal).p;
    const offset: Pt = card.role === "support" ? [here[0] + 700, here[1] + 700] : here;
    if (showOurs) portrait(`m-${card.role}`, offset, card.champion);
  }
  return (
    <svg className="map" viewBox={`0 0 ${S} ${S}`} role="img"
      aria-label="Summoner's Rift map with our players, safe lines and their jungler's likely location">{els}{placed}{pins}{children}</svg>
  );
}
