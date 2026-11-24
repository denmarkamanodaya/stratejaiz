import type { GamePlan, Insight, InsightsOut } from "../../services/api";
import { pct } from "../../lib/format";
import { momentum } from "../../lib/story";
import { InsightStory } from "../story/InsightStory";
import { useMounted } from "./motion";

/** Win-chance gauge: a half ring from 0 to 100% with the 50% mark; the arc grows in on mount. */
function Gauge({ p }: { p: number }) {
  const on = useMounted(p);
  const r = 110, len = Math.PI * r;
  return (
    <svg className="st-gauge" viewBox="0 0 260 150" role="img" aria-label={`Draft win chance ${pct(p, 1)}`}>
      <path d="M20 130 A110 110 0 0 1 240 130" fill="none" stroke="var(--line)" strokeWidth="16" strokeLinecap="round" />
      <path d="M20 130 A110 110 0 0 1 240 130" fill="none" stroke="var(--us)" strokeWidth="16" strokeLinecap="round"
        strokeDasharray={len} strokeDashoffset={on ? len * (1 - p) : len} className="st-gauge-arc" />
      <line x1="130" y1="8" x2="130" y2="32" stroke="var(--muted)" strokeWidth="2" />
      <text x="130" y="6" textAnchor="middle" fontSize="11" fill="var(--muted)">50%</text>
    </svg>
  );
}

/** Small momentum strip: win chance on the plan (gold) over the even line, with who has more spikes. */
function MiniStory({ plan }: { plan: GamePlan }) {
  const on = useMounted(plan);
  const W = 1000, H = 72, END = 35;
  const X = (m: number) => (m / END) * W;
  const Y = (p: number) => H - 8 - ((Math.min(0.95, Math.max(0.35, p)) - 0.35) / 0.6) * (H - 16);
  const steps = momentum(plan.phases);
  let d = `M0 ${Y(steps[0]?.wp ?? 0.5)}`;
  for (const s of steps.slice(1)) d += ` H${X(s.t / 60)} V${Y(s.wp)}`;
  d += ` H${W}`;
  return (
    <svg className="st-mini" viewBox={`0 0 ${W} ${H}`} preserveAspectRatio="none" role="img" aria-label="Win chance on the plan over the game">
      {plan.spike_curve.map((c) => {
        const v = c.ours - c.theirs;
        if (!v) return null;
        return <rect key={c.minute} x={X(c.minute)} y={v > 0 ? 6 : H / 2} width={X(1) - 2} height={H / 2 - 8} fill={v > 0 ? "var(--us)" : "var(--them)"} opacity={0.14} />;
      })}
      {plan.phases.slice(1).map((p) => <line key={p.key} x1={X(p.from_s / 60)} x2={X(p.from_s / 60)} y1={0} y2={H} stroke="var(--line)" vectorEffect="non-scaling-stroke" />)}
      <line x1={0} x2={W} y1={Y(plan.estimate.start_wp)} y2={Y(plan.estimate.start_wp)} stroke="var(--muted)" strokeDasharray="4 5" vectorEffect="non-scaling-stroke" />
      <path d={d} fill="none" stroke="var(--gold)" strokeWidth={2.5} vectorEffect="non-scaling-stroke" pathLength={100} className={`st-draw${on ? " on" : ""}`} />
    </svg>
  );
}

/** Brief (D-121, D-122): the draft win chance, the ranked plan insights and the game at a glance. */
export function BriefPage({ plan, insights, onOpen, onAll, onStory }: {
  plan: GamePlan; insights: InsightsOut | null; onOpen: (i: Insight) => void; onAll: () => void; onStory: () => void;
}) {
  const e = plan.estimate;
  return (
    <div className="st-page">
      <div className="st-hero">
        <div className="st-gauge-wrap">
          <Gauge p={e.wp} />
          <b className="num st-big">{pct(e.wp, 1)}</b>
          <span className="st-faint">draft win chance · start (side and team records) {pct(e.start_wp, 1)} {e.lane_edge >= 0 ? "+" : "−"} lane edge {Math.abs(e.lane_edge * 100).toFixed(1)} pts · {e.lanes_counted} lanes</span>
        </div>
        <div className="is-head">
          <span className="st-kicker">Step 3 · Game plan</span>
          <h1 className="is-h1">{insights?.headline ?? "How we win this game"}</h1>
          <p className="is-lead">{insights?.lead ?? ""}</p>
        </div>
      </div>
      <InsightStory data={insights} onOpen={onOpen} onAll={onAll} allLabel="All plan evidence" showHead={false} />
      <div className="st-glance">
        <div className="st-row"><h3 className="st-kicker">The game at a glance</h3><button type="button" className="st-link" onClick={onStory}>Open the game story →</button></div>
        <MiniStory plan={plan} />
        <span className="st-faint">Gold: win chance if our plan works · dashed: even game · blue / red: who has more power spikes</span>
      </div>
    </div>
  );
}
