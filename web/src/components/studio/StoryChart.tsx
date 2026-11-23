import type { GamePlan } from "../../services/api";
import { ACTION_LABEL, clock, pct, signedPct } from "../../lib/format";
import { OBJ_LABEL, SPIKE_LABEL } from "../../lib/markers";
import type { Phase } from "../../lib/plan";
import { momentum } from "../../lib/story";
import { useMounted, useTip } from "./motion";

const W = 1200;
const L = 118; // label column
const R = 16;
const END_MIN = 35;
const ROW = { wp: [26, 150], power: [172, 222], plan: [246, 300], habits: [314, 366], danger: [380, 426] } as const;

interface Mark { t: number; label: string; tip: React.ReactNode; small?: boolean }

const act = (a: string) => ACTION_LABEL[a] ?? a;
const X = (min: number) => L + (Math.min(END_MIN, Math.max(0, min)) / END_MIN) * (W - L - R);

const CHAR_PX = 6.6; // approximate label width per character at 12px, in chart units

/** Keeps a label only when it does not overlap the previous label in its row (centred or left-aligned). */
function labelled(marks: Mark[], centred = false, offset = -6, iconsBlock = true): (Mark & { show: boolean })[] {
  const sorted = [...marks].sort((a, b) => a.t - b.t);
  const xs = sorted.map((m) => X(m.t / 60));
  let lastEnd = -Infinity;
  return sorted.map((m, i) => {
    const x = xs[i]!;
    const w = m.label.length * CHAR_PX;
    const start = centred ? x - w / 2 : x + offset;
    // A label also gives way to any other icon of its row inside its span.
    const blocked = iconsBlock && xs.some((o, j) => j !== i && Math.abs(o - x) >= 14 && o > start - 6 && o < start + w + 6);
    const show = !m.small && start > lastEnd + 8 && !blocked;
    if (show) lastEnd = start + w;
    return { ...m, show };
  });
}

interface StoryChartProps { plan: GamePlan; current: string; t: number; onPhase: (p: Phase) => void }

/** The game story (D-121, docs/design/prep-calm-mock.html): win chance on the plan, power, our decisions,
 *  their objective habits and danger on one minute axis. Hover any mark for its numbers; click a phase. */
export function StoryChart({ plan, current, t, onPhase }: StoryChartProps) {
  const on = useMounted(plan);
  const { show, hide, node } = useTip();
  const Y = (p: number) => ROW.wp[1] - ((Math.min(0.85, Math.max(0.35, p)) - 0.35) / 0.5) * (ROW.wp[1] - ROW.wp[0]);
  const steps = momentum(plan.phases);
  let d = `M${X(0)} ${Y(steps[0]?.wp ?? 0.5)}`;
  for (const s of steps.slice(1)) d += ` H${X(s.t / 60)} V${Y(s.wp)}`;
  d += ` H${X(END_MIN)}`;
  const maxDiff = Math.max(1, ...plan.spike_curve.map((c) => Math.abs(c.ours - c.theirs)));
  const mid = (ROW.power[0] + ROW.power[1]) / 2;

  const decisions: Mark[] = [];
  for (const p of plan.phases) {
    const best = p.options[0];
    if (best) {
      const run = p.options[1];
      const reply = p.line.steps[0]?.replies[0];
      decisions.push({ t: p.decision_s, label: `${act(best.action)} ${signedPct(best.dwp)}`, tip: (
        <><b>{clock(p.decision_s)} · {act(best.action)}</b><br />{signedPct(best.dwp)} win chance · n {best.n}
          {run && <><br /><span className="st-faint">Runner-up: {act(run.action)} {signedPct(run.dwp)}</span></>}
          {reply && <><br /><span className="st-faint">Their usual reply: {act(reply.reply)} {pct(reply.p)}</span></>}
          <br /><span className="st-faint">Assumes the take succeeds.</span></>) });
    }
    for (const s of p.line.steps) {
      if (s.t > p.decision_s && s.t < p.to_s) {
        decisions.push({ t: s.t, small: true, label: act(s.action), tip: <><b>{clock(s.t)} · pros' line</b><br />{act(s.action)} {signedPct(s.dwp)} · n {s.n}</> });
      }
    }
  }
  const habits: Mark[] = [];
  for (const p of plan.phases) {
    for (const tm of p.timings) {
      if (tm.kind === "objective") {
        habits.push({ t: tm.t, label: OBJ_LABEL[tm.objective ?? ""] ?? tm.objective ?? "", tip: <><b>{clock(tm.t)} · {OBJ_LABEL[tm.objective ?? ""] ?? tm.objective}</b>{tm.their_first_rate != null && <><br />they take it first {pct(tm.their_first_rate)}</>} · n {tm.n}</> });
      } else if (tm.kind === "drop") {
        habits.push({ t: tm.t, label: `Herald ${tm.lane}`, tip: <><b>{clock(tm.t)} · Herald drop</b><br />{tm.lane === "river" ? "in the river" : `${tm.lane} lane`} · {pct(tm.share)} of their drops · n {tm.n}</> });
      }
    }
  }
  for (const b of plan.story) {
    if (b.kind === "baron") habits.push({ t: b.t, label: "Their Baron", tip: <><b>~{clock(b.t)} · their first Baron</b><br />first Baron {pct(b.p)} · {b.towers?.toFixed(1)} towers in the buff · ends {pct(b.ended)} · n {b.n}</> });
  }
  const danger: Mark[] = [];
  for (const p of plan.phases) {
    const g = p.danger.first_gank;
    if (g) danger.push({ t: g.t, label: `Gank ${g.lane}`, tip: <><b>~{clock(g.t)} · gank risk peak</b><br />{g.lane} lane · {pct(g.p)} of their games · n {g.n}</> });
    for (const s of p.danger.their_spikes) danger.push({ t: s.t, label: `${s.champion} ${SPIKE_LABEL[s.spike] ?? s.spike}`, tip: <><b>~{clock(s.t)} · their power spike</b><br />{s.champion} {SPIKE_LABEL[s.spike] ?? s.spike}</> });
  }

  let k = 0;
  const pop = () => ({ animationDelay: `${300 + (k++) * 45}ms` });
  return (
    <div className="st-chart">
      <svg viewBox={`0 0 ${W} 446`} role="img" aria-label="Game story: win chance, power, our plan, their habits and danger by minute">
        {plan.phases.map((p, i) => (
          <g key={p.key} onClick={() => onPhase(p)} className="st-phase">
            <rect x={X(p.from_s / 60)} y={0} width={X(p.to_s / 60) - X(p.from_s / 60)} height={430} className={p.key === current ? "on" : ""} />
            <text x={X(p.from_s / 60) + 8} y={14} className="st-phase-name">{p.name.toUpperCase()}</text>
            {i > 0 && <line x1={X(p.from_s / 60)} x2={X(p.from_s / 60)} y1={0} y2={430} stroke="var(--line)" />}
          </g>
        ))}
        {[["Win chance", 92], ["Power", 201], ["Our plan", 277], ["Their habits", 343], ["Danger", 406]].map(([s, y]) => (
          <text key={s} x={0} y={y} className="st-row-name">{s}</text>
        ))}
        {[0.4, 0.5, 0.6, 0.7, 0.8].map((p) => (
          <g key={p}><line x1={L} x2={W - R} y1={Y(p)} y2={Y(p)} stroke="var(--line)" strokeDasharray={p === 0.5 ? undefined : "2 5"} />
            <text x={L - 6} y={Y(p) + 4} textAnchor="end" className="st-tick">{Math.round(p * 100)}%</text></g>
        ))}
        <path d={`${d} V${Y(0.35)} H${X(0)} Z`} fill="var(--gold)" opacity={on ? 0.12 : 0} className="st-fade" />
        <line x1={L} x2={W - R} y1={Y(plan.estimate.start_wp)} y2={Y(plan.estimate.start_wp)} stroke="var(--muted)" strokeDasharray="5 5" />
        <path d={d} fill="none" stroke="var(--gold)" strokeWidth={2.6} pathLength={100} className={`st-draw${on ? " on" : ""}`} />
        <line x1={L} x2={W - R} y1={mid} y2={mid} stroke="var(--line)" />
        {plan.spike_curve.map((c) => {
          const v = (c.ours - c.theirs) / maxDiff;
          if (!v) return null;
          const h = Math.abs(v) * ((ROW.power[1] - ROW.power[0]) / 2 - 2);
          return (
            <rect key={c.minute} x={X(c.minute) + 1} y={v > 0 ? mid - h : mid} width={X(1) - X(0) - 2} height={h} rx={2}
              fill={v > 0 ? "var(--us)" : "var(--them)"} className={`st-bar ${v > 0 ? "up" : "down"}${on ? " on" : ""}`}
              style={{ transitionDelay: `${c.minute * 12}ms` }}
              onMouseMove={(e) => show(e, <><b>{c.minute} min</b><br />{v > 0 ? "We" : "They"} reach more power spikes ({c.ours} vs {c.theirs})</>)} onMouseLeave={hide} />
          );
        })}
        {labelled(decisions, false, -6, false).map((m) => (
          <g key={`d${m.t}${m.label}`} className="st-mark" style={pop()} onMouseMove={(e) => show(e, m.tip)} onMouseLeave={hide}>
            <rect x={X(m.t / 60) - (m.small ? 5 : 8)} y={273 - (m.small ? 5 : 8)} width={m.small ? 10 : 16} height={m.small ? 10 : 16}
              transform={`rotate(45 ${X(m.t / 60)} 273)`} fill="var(--gold)" opacity={m.small ? 0.6 : 1} />
            {m.show && <text x={X(m.t / 60) - 6} y={258} className="st-mark-label">{m.label}</text>}
          </g>
        ))}
        {labelled(habits, true).map((m) => (
          <g key={`h${m.t}${m.label}`} className="st-mark" style={pop()} onMouseMove={(e) => show(e, m.tip)} onMouseLeave={hide}>
            <circle cx={X(m.t / 60)} cy={334} r={7.5} fill="var(--them)" opacity={0.85} />
            {m.show && <text x={X(m.t / 60)} y={360} textAnchor="middle" className="st-mark-small">{m.label}</text>}
          </g>
        ))}
        {labelled(danger, false, 11).map((m) => (
          <g key={`x${m.t}${m.label}`} className="st-mark" style={pop()} onMouseMove={(e) => show(e, m.tip)} onMouseLeave={hide}>
            <path d={`M${X(m.t / 60)} 392 L${X(m.t / 60) + 8} 406 L${X(m.t / 60) - 8} 406 Z`} fill="var(--them)" />
            {m.show && <text x={X(m.t / 60) + 11} y={405} className="st-mark-small">{m.label}</text>}
          </g>
        ))}
        <line x1={X(t / 60)} x2={X(t / 60)} y1={18} y2={430} stroke="var(--fg)" strokeWidth={1.5} strokeDasharray="3 3" className="st-playhead" />
        {Array.from({ length: 8 }, (_, i) => i * 5).map((m) => <text key={m} x={X(m)} y={444} textAnchor="middle" className="st-tick">{m}:00</text>)}
      </svg>
      {node}
    </div>
  );
}
