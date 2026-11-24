import type { GamePlan } from "../../services/api";
import { END_S } from "../../lib/markers";
import { ACTION_LABEL, clock } from "../../lib/format";
import { momentum } from "../../lib/story";

interface StoryRibbonProps {
  plan: GamePlan; t: number; onSeek: (t: number) => void;
  /** V2 (D-142): decisions drawn on the curve as diamonds sized by their win-chance change; click jumps. */
  onDecision?: (beatIndex: number) => void; currentBeat?: number | null;
}

const W = 1000;
const H = 64;
const X = (t: number) => (t / END_S) * W;
const Y = (p: number) => H - 4 - ((Math.min(1, Math.max(0.3, p)) - 0.3) / 0.7) * (H - 10);
const TONE: Record<string, string> = { decision: "var(--gold)", line: "var(--gold)", objective: "var(--them)", drop: "var(--them)", baron: "var(--baron)", gank: "var(--them)", phase: "var(--fg)" };

/** Momentum above the scrubber: win chance on the plan (gold), even game (dashed), who has more spikes (bands). */
export function StoryRibbon({ plan, t, onSeek, onDecision, currentBeat = null }: StoryRibbonProps) {
  const steps = momentum(plan.phases);
  let d = `M0 ${Y(steps[0]?.wp ?? 0.5)}`;
  for (const s of steps.slice(1)) d += ` H${X(s.t)} V${Y(s.wp)}`;
  d += ` H${W}`;
  const wpNow = steps.filter((s) => s.t <= t).pop()?.wp ?? plan.estimate.start_wp;
  const maxDiff = Math.max(1, ...plan.spike_curve.map((c) => Math.abs(c.ours - c.theirs)));
  return (
    <div className="ribbon-wrap">
      <svg className="ribbon" viewBox={`0 0 ${W} ${H}`} preserveAspectRatio="none" role="img" aria-label="Win chance on the plan and who has more power spikes"
        onClick={(e) => { const r = e.currentTarget.getBoundingClientRect(); onSeek(((e.clientX - r.left) / r.width) * END_S); }}>
        {plan.spike_curve.map((c) => {
          const v = (c.ours - c.theirs) / maxDiff;
          if (!v) return null;
          return <rect key={c.minute} x={X(c.minute * 60)} y={v > 0 ? H / 2 - v * 24 : H / 2} width={X(60) - 1} height={Math.abs(v) * 24}
            fill={v > 0 ? "var(--us)" : "var(--them)"} fillOpacity={0.22} />;
        })}
        {plan.phases.map((p) => <line key={p.key} x1={X(p.from_s)} x2={X(p.from_s)} y1={0} y2={H} stroke="var(--line)" strokeDasharray="3 3" />)}
        <line x1={0} x2={W} y1={Y(plan.estimate.start_wp)} y2={Y(plan.estimate.start_wp)} stroke="var(--muted)" strokeDasharray="4 4" vectorEffect="non-scaling-stroke" />
        <path d={d} fill="none" stroke="var(--gold)" strokeWidth={2.2} vectorEffect="non-scaling-stroke" />
        {plan.story.map((b, i) => <circle key={i} cx={X(b.t)} cy={H - 2.5} r={2.2} fill={b.kind === "spike" ? (b.team === "ours" ? "var(--us)" : "var(--them)") : TONE[b.kind]} />)}
        <line x1={X(t)} x2={X(t)} y1={0} y2={H} stroke="var(--fg)" strokeWidth={2} vectorEffect="non-scaling-stroke" />
        <circle cx={X(t)} cy={Y(wpNow)} r={4} fill="var(--gold)" stroke="var(--panel)" strokeWidth={1.5} vectorEffect="non-scaling-stroke" />
      </svg>
      {onDecision && plan.story.map((b, i) => {
        if (b.kind !== "decision") return null;
        const size = 12 + Math.min(0.12, Math.abs(b.dwp ?? 0)) * 110;
        const wpAt = steps.filter((s) => s.t <= b.t).pop()?.wp ?? plan.estimate.start_wp;
        const label = `${ACTION_LABEL[b.action ?? ""] ?? b.action} ${(b.dwp ?? 0) >= 0 ? "+" : "−"}${Math.abs((b.dwp ?? 0) * 100).toFixed(1)}`;
        return (
          <button key={i} type="button" className={`rb-dec${i === currentBeat ? " on" : ""}`} onClick={() => onDecision(i)}
            style={{ left: `${(X(b.t) / W) * 100}%`, top: `${(Y(wpAt) / H) * 100}%`, width: size, height: size }}
            title={`${clock(b.t)} · ${label} win chance${b.n != null ? ` · n ${b.n}` : ""}`} aria-label={`Jump to the ${clock(b.t)} decision: ${label}`}>
            <i className="rb-gem" aria-hidden="true" /><span className="rb-lab">{label}</span>
          </button>
        );
      })}
      <div className="ribbon-legend">
        <span><i style={{ background: "var(--gold)" }} />win chance on the plan</span><span><i style={{ background: "var(--muted)" }} />even game</span>
        <span><i style={{ background: "var(--us)" }} />we have more spikes</span><span><i style={{ background: "var(--them)" }} />they have more spikes</span>
        {onDecision && <span><b className="rb-key" />decision · size = win-chance change · click to jump</span>}
      </div>
    </div>
  );
}
