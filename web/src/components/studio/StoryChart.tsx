import type { GamePlan } from "../../services/api";
import { ACTION_LABEL, clock, pct, signedPct } from "../../lib/format";
import { OBJ_LABEL, SPIKE_LABEL } from "../../lib/markers";
import type { Phase } from "../../lib/plan";
import { momentum } from "../../lib/story";
import { useMounted, useTip } from "./motion";

// The game story chart (D-121, redesigned D-149 from docs/design/story-redesign mock): one smooth
// win-chance curve, numbered pins where it moves or where their habits land, details in a hover
// tooltip, a what-if drawn as its own dashed path against the plan, and thin detail lanes on demand.

const W = 1200;
const L = 56; // tick column
const R = 16;
const END_MIN = 35;
const TOP = 34;
const BOT = 262;
const RISE_S = 90; // a move's effect drawn over 90 s after its decision time
const NEAR_MIN = 1.2; // the tooltip snaps to a pin this close (minutes)

interface Pin { t: number; kind: "gold" | "them"; title: string; tip: React.ReactNode; n: number | null; major: boolean }
interface StoryChartProps {
  plan: GamePlan;
  /** The plan with no what-if, drawn under a what-if path; null when no what-if is active. */
  base: GamePlan | null;
  current: string;
  t: number;
  onPhase: (p: Phase) => void;
}

const act = (a: string) => ACTION_LABEL[a] ?? a;
const X = (min: number) => L + (Math.min(END_MIN, Math.max(0, min)) / END_MIN) * (W - L - R);
const Y = (p: number) => BOT - ((Math.min(0.9, Math.max(0.3, p)) - 0.3) / 0.6) * (BOT - TOP);
const smooth = (u: number) => u * u * (3 - 2 * u);

/** Win chance at clock `s` (seconds) on the smoothed plan curve: flat between moves, an S-rise
 *  over RISE_S after each move. Pure; the steps come from `momentum`. */
export function curveAt(steps: readonly { t: number; wp: number }[], s: number): number {
  let wp = steps[0]?.wp ?? 0.5;
  for (let i = 1; i < steps.length; i++) {
    const st = steps[i]!;
    if (s < st.t) break;
    const u = Math.min(1, (s - st.t) / RISE_S);
    wp = wp + (st.wp - wp) * smooth(u);
  }
  return wp;
}

function pathOf(steps: readonly { t: number; wp: number }[], from = 0): string {
  let d = "";
  for (let s = from; s <= END_MIN * 60; s += 15) d += `${d ? " L" : "M"}${X(s / 60).toFixed(1)} ${Y(curveAt(steps, s)).toFixed(1)}`;
  return d;
}

function pinsOf(plan: GamePlan): Pin[] {
  const out: Pin[] = [];
  for (const p of plan.phases) {
    const best = p.options[0];
    if (best) {
      const run = p.options[1];
      const reply = p.line.steps[0]?.replies[0];
      out.push({ t: p.decision_s, kind: "gold", major: true, n: best.n, title: `${act(best.action)} ${signedPct(best.dwp)}`, tip: (
        <>{run && <>Runner-up: {act(run.action)} {signedPct(run.dwp)}<br /></>}
          {reply && <>Their usual reply: {act(reply.reply)} {pct(reply.p)}<br /></>}
          <span className="st-faint">Win chance if it lands: {pct(best.wp_after)}. Assumes the take succeeds.</span></>) });
    }
    for (const s of p.line.steps) {
      if (s.t > p.decision_s && s.t < p.to_s) out.push({ t: s.t, kind: "gold", major: false, n: s.n, title: `Pros' line: ${act(s.action)} ${signedPct(s.dwp)}`, tip: <span className="st-faint">Next move on the pros' line after the decision. Win chance after: {pct(s.wp_after)}.</span> });
    }
    for (const tm of p.timings) {
      if (tm.kind === "objective") {
        const name = OBJ_LABEL[tm.objective ?? ""] ?? tm.objective ?? "";
        out.push({ t: tm.t, kind: "them", major: true, n: tm.n, title: `Their ${name.toLowerCase()} timing`, tip: tm.their_first_rate != null ? <>They take it first {pct(tm.their_first_rate)} of games.</> : <>Their usual time for it.</> });
      }
    }
    const g = p.danger.first_gank;
    if (g) out.push({ t: g.t, kind: "them", major: true, n: g.n, title: `Gank risk ${g.lane}`, tip: <>Their jungler's gank peak: {g.lane} lane in {pct(g.p)} of their games.</> });
  }
  for (const b of plan.story) {
    if (b.kind === "baron") out.push({ t: b.t, kind: "them", major: true, n: b.n ?? null, title: "Their first Baron", tip: <>First Baron {pct(b.p)} · {b.towers?.toFixed(1)} towers in the buff · ends the game {pct(b.ended)}.</> });
  }
  return out.filter((p) => p.t <= END_MIN * 60).sort((a, b) => a.t - b.t);
}

/** Win chance on the plan by minute, with numbered pins and a hover tooltip; click a phase to focus it. */
export function StoryChart({ plan, base, current, t, onPhase }: StoryChartProps) {
  const on = useMounted(plan);
  const { show, hide, node } = useTip();
  const main = base ?? plan; // the plan curve stays gold; a what-if draws on top of it
  const steps = momentum(main.phases);
  const alt = base ? momentum(plan.phases) : null;
  const altFrom = base ? (plan.scenarios.find((s) => s.key === plan.scenario)?.t ?? 0) : 0;
  const pins = pinsOf(main);
  let k = 0;
  const numbered = pins.map((p) => ({ ...p, no: p.major ? ++k : null }));
  const endWp = curveAt(steps, END_MIN * 60);
  const altEnd = alt ? curveAt(alt, END_MIN * 60) : null;

  const onMove = (e: React.MouseEvent<SVGSVGElement>) => {
    const box = e.currentTarget.getBoundingClientRect();
    const vx = (e.clientX - box.left) * (W / box.width);
    if (vx < L || vx > W - R) { hide(); return; }
    const min = ((vx - L) / (W - L - R)) * END_MIN;
    let near: (typeof numbered)[number] | null = null;
    for (const p of numbered) if (Math.abs(p.t / 60 - min) < NEAR_MIN && (!near || Math.abs(p.t / 60 - min) < Math.abs(near.t / 60 - min))) near = p;
    const s = near ? near.t : min * 60;
    const wp = curveAt(steps, s);
    const what = alt && s >= altFrom ? <> · what-if {pct(curveAt(alt, s))}</> : null;
    show(e, near
      ? <><b>{near.no != null && <span className={`st-pinno ${near.kind}`}>{near.no}</span>}{clock(near.t)} · {near.title}</b>{near.n != null && <> <span className="st-faint">n {near.n}</span></>}<br />{near.tip}<br /><span className="st-tipwp">win chance here {pct(wp)}{what}</span></>
      : <><b>{clock(s)}</b><br /><span className="st-tipwp">win chance if the plan works {pct(wp)}{what}</span></>);
  };

  let gap = "";
  if (alt) {
    const top: string[] = [], bottom: string[] = [];
    for (let s = altFrom; s <= END_MIN * 60; s += 15) { top.push(`${X(s / 60)} ${Y(curveAt(steps, s))}`); bottom.unshift(`${X(s / 60)} ${Y(curveAt(alt, s))}`); }
    gap = `M${top.join(" L")} L${bottom.join(" L")} Z`;
  }
  // Pins sit on the curve; a pin within 22 units of the previous one lifts above it.
  const xs: number[] = [];
  const placed = numbered.map((p) => {
    const x = X(p.t / 60);
    const lift = p.no == null ? 0 : xs.filter((o) => Math.abs(o - x) < 22).length;
    if (p.no != null) xs.push(x);
    return { ...p, x, y: Y(curveAt(steps, p.t)) - lift * 24 };
  });

  return (
    <div className="st-chart">
      <svg viewBox={`0 0 ${W} 290`} role="img" aria-label="Win chance if the plan works, by minute, with numbered moments" onMouseMove={onMove} onMouseLeave={hide}>
        {main.phases.map((p, i) => (
          <g key={p.key} onClick={() => onPhase(p)} className="st-phase">
            <rect x={X(p.from_s / 60)} y={TOP - 22} width={X(p.to_s / 60) - X(p.from_s / 60)} height={BOT - TOP + 22} className={p.key === current ? "on" : ""} />
            <text x={X(p.from_s / 60) + 8} y={TOP - 8} className="st-phase-name">{p.name.toUpperCase()}</text>
            {i > 0 && <line x1={X(p.from_s / 60)} x2={X(p.from_s / 60)} y1={TOP - 22} y2={BOT} stroke="var(--line)" />}
          </g>
        ))}
        {[0.4, 0.5, 0.6, 0.7, 0.8].map((p) => (
          <g key={p}><line x1={L} x2={W - R} y1={Y(p)} y2={Y(p)} stroke="var(--line)" strokeDasharray={p === 0.5 ? undefined : "2 5"} />
            <text x={L - 6} y={Y(p) + 4} textAnchor="end" className="st-tick">{Math.round(p * 100)}%</text></g>
        ))}
        <path d={`${pathOf(steps)} L${X(END_MIN)} ${BOT} L${X(0)} ${BOT} Z`} fill="var(--gold)" opacity={on ? 0.1 : 0} className="st-fade" />
        {alt && <path d={gap} fill="var(--them)" opacity={0.14} />}
        {alt && <path d={pathOf(alt, altFrom)} fill="none" stroke="var(--them)" strokeWidth={2} strokeDasharray="6 5" />}
        <path d={pathOf(steps)} fill="none" stroke="var(--gold)" strokeWidth={2.6} pathLength={100} className={`st-draw${on ? " on" : ""}`} />
        <text x={W - R - 4} y={Y(endWp) - 9} textAnchor="end" className="st-end gold">our plan {pct(endWp)}</text>
        {altEnd != null && <text x={W - R - 4} y={Y(altEnd) + 18} textAnchor="end" className="st-end them">what-if {pct(altEnd)}</text>}
        <text x={W - R - 4} y={Y(0.5) - 5} textAnchor="end" className="st-tick">even 50%</text>
        {placed.map((p) => (
          <g key={`${p.kind}${p.t}${p.title}`} className={`st-pin ${p.kind}`} style={{ animationDelay: `${300 + (p.no ?? 0) * 45}ms` }}>
            {p.no != null && <line x1={p.x} x2={p.x} y1={p.y} y2={BOT} className="st-pin-stem" />}
            {p.no != null
              ? <><circle cx={p.x} cy={p.y} r={10.5} className="st-pin-c" /><text x={p.x} y={p.y + 4} textAnchor="middle" className="st-pin-n">{p.no}</text></>
              : <circle cx={p.x} cy={p.y} r={3.5} className="st-pin-dot" />}
          </g>
        ))}
        <line x1={X(t / 60)} x2={X(t / 60)} y1={TOP - 22} y2={BOT} stroke="var(--fg)" strokeWidth={1.5} strokeDasharray="3 3" className="st-playhead" />
        {Array.from({ length: 8 }, (_, i) => i * 5).map((m) => <text key={m} x={X(m)} y={BOT + 20} textAnchor="middle" className="st-tick">{m}:00</text>)}
      </svg>
      <details className="st-lanes">
        <summary>Detail lanes: power, their habits and danger (hover a tick)</summary>
        <DetailLanes plan={main} />
      </details>
      {node}
    </div>
  );
}

/** Thin ticks for power spikes, their habits and danger; labels only in the tooltip. */
function DetailLanes({ plan }: { plan: GamePlan }) {
  const { show, hide, node } = useTip();
  const maxDiff = Math.max(1, ...plan.spike_curve.map((c) => Math.abs(c.ours - c.theirs)));
  const rows: [string, number][] = [["Power", 22], ["Their habits", 58], ["Danger", 92]];
  const habits: { t: number; tip: React.ReactNode }[] = [];
  const danger: { t: number; tip: React.ReactNode }[] = [];
  for (const p of plan.phases) {
    for (const tm of p.timings) {
      if (tm.kind === "objective") habits.push({ t: tm.t, tip: <><b>{clock(tm.t)} · {OBJ_LABEL[tm.objective ?? ""] ?? tm.objective}</b>{tm.their_first_rate != null && <><br />they take it first {pct(tm.their_first_rate)}</>} · n {tm.n}</> });
      else if (tm.kind === "drop") habits.push({ t: tm.t, tip: <><b>{clock(tm.t)} · Herald drop</b><br />{tm.lane === "river" ? "in the river" : `${tm.lane} lane`} · {pct(tm.share)} of their drops · n {tm.n}</> });
    }
    const g = p.danger.first_gank;
    if (g) danger.push({ t: g.t, tip: <><b>~{clock(g.t)} · gank risk peak</b><br />{g.lane} lane · {pct(g.p)} of their games · n {g.n}</> });
    for (const s of p.danger.their_spikes) danger.push({ t: s.t, tip: <><b>~{clock(s.t)} · their power spike</b><br />{s.champion} {SPIKE_LABEL[s.spike] ?? s.spike}</> });
  }
  return (
    <svg viewBox={`0 0 ${W} 110`} className="st-lanes-svg" role="img" aria-label="Detail lanes">
      {rows.map(([name, y]) => <g key={name}><text x={0} y={y + 4} className="st-tick">{name}</text><line x1={L + 40} x2={W - R} y1={y} y2={y} stroke="var(--line)" /></g>)}
      {plan.spike_curve.map((c) => {
        const v = (c.ours - c.theirs) / maxDiff;
        if (!v) return null;
        const h = Math.abs(v) * 14;
        return <rect key={c.minute} x={X(c.minute) + 1} y={v > 0 ? 22 - h : 22} width={X(1) - X(0) - 2} height={h} rx={2} fill={v > 0 ? "var(--us)" : "var(--them)"}
          onMouseMove={(e) => show(e, <><b>{c.minute} min</b><br />{v > 0 ? "We" : "They"} reach more power spikes ({c.ours} vs {c.theirs})</>)} onMouseLeave={hide} />;
      })}
      {habits.map((h) => <circle key={`h${h.t}`} cx={X(h.t / 60)} cy={58} r={5} fill="var(--them)" onMouseMove={(e) => show(e, h.tip)} onMouseLeave={hide} />)}
      {danger.map((d, i) => <path key={`d${d.t}${i}`} d={`M${X(d.t / 60)} 85 l6 11 h-12 z`} fill="var(--them)" onMouseMove={(e) => show(e, d.tip)} onMouseLeave={hide} />)}
      {node}
    </svg>
  );
}
