import type { Dragons, Duels, GamePlan } from "../../services/api";
import { clock, pct, ROLE_LABEL } from "../../lib/format";
import { OBJ_LABEL } from "../../lib/markers";
import { windowText } from "../../lib/plan";
import { momentum } from "../../lib/story";
import { WinConditions } from "../plan/WinConditions";
import { N } from "../ui/N";
import { useMounted } from "./motion";

const METRIC_WORD: Record<string, string> = { cs: "CS", gold: "gold", damage: "damage", vision: "vision", kp: "kill participation", deaths: "deaths" };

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

interface Say { tone: "us" | "them" | ""; title: React.ReactNode; detail: React.ReactNode }

/** Brief (D-121): the draft win chance, three things to tell the team, other facts and the game at a glance. */
export function BriefPage({ plan, dragons, duels, onStory }: { plan: GamePlan; dragons: Dragons | null; duels: Duels | null; onStory: () => void }) {
  const c = plan.conditions;
  const e = plan.estimate;
  const says: Say[] = [];
  if (c.edges.length) {
    says.push({ tone: "us", title: <>Play through <span>{c.edges.slice(0, 2).map((l) => ROLE_LABEL[l.role]).join(" and ")}</span>: we are favoured there.</>,
      detail: <>{c.edges.slice(0, 2).map((l, i) => <span key={l.role}>{i > 0 && " · "}{l.ours} vs {l.theirs} {pct(l.p_lane)} <N n={l.basis_games} /></span>)}</> });
  } else {
    says.push({ tone: "", title: <>No lane where we are clearly favoured.</>, detail: <>Lanes with 10+ games of basis: {c.lanes_counted} of 5.</> });
  }
  const comfort = c.their_comfort[0];
  if (comfort) {
    says.push({ tone: "them", title: <>Respect their <span>{comfort.champion}</span>: a comfort pick.</>,
      detail: <>{plan.their_team.name} is {comfort.wins}/{comfort.games} on it, +{Math.round(comfort.edge * 100)} pts over other teams <N n={comfort.n} /></> });
  } else if (c.snowball) {
    says.push({ tone: "them", title: <>Don't feed them a lead: they <span>{c.snowball.lead_conversion >= 0.8 ? "close out leads" : "give leads back"}</span>.</>,
      detail: <>They win {pct(c.snowball.lead_conversion)} of games they lead <N n={c.snowball.n} lowData={c.snowball.low_data} /></> });
  }
  says.push({ tone: "", title: <>Our window is <span className="gold-c">{c.windows.ours.length ? windowText(c.windows.ours) : "none"}</span>{c.windows.theirs.length ? <>; avoid even fights at {windowText(c.windows.theirs)}</> : null}.</>,
    detail: <>Minutes where our comp reaches more item and level-6 power spikes than theirs.</> });
  const also: React.ReactNode[] = [];
  if (comfort && c.snowball) also.push(<>When {plan.their_team.name} leads they win <b>{pct(c.snowball.lead_conversion)}</b>; they come back {pct(c.snowball.comeback_rate)} <N n={c.snowball.n} lowData={c.snowball.low_data} /></>);
  if (c.objective) also.push(<>They take the first <b>{OBJ_LABEL[c.objective.objective] ?? c.objective.objective}</b> in {pct(c.objective.their_first_rate)} of games{c.objective.t != null ? `, ~${clock(c.objective.t)}` : ""} <N n={c.objective.n} lowData={c.objective.low_data} /></>);
  if (c.weak.length) also.push(<>Lanes to hold: <b>{c.weak.map((l) => `${l.ours} vs ${l.theirs} ${pct(l.p_lane)}`).join(", ")}</b></>);
  if (dragons?.fight_for.length || dragons?.give_up.length) also.push(<>Dragons: they fight for <b>{dragons.fight_for.join(", ") || "none"}</b>, give up <b>{dragons.give_up.join(", ") || "none"}</b></>);
  const st = duels?.standouts.find((s) => s.team === "theirs");
  if (st) also.push(<>{st.player} ({st.champion}): {METRIC_WORD[st.metric]} <b>{st.rel != null ? `${st.rel >= 0 ? "+" : "−"}${Math.abs(Math.round(st.rel * 100))}%` : ""}</b> vs the role <N n={st.games} /></>);
  return (
    <div className="st-page">
      <div className="st-hero">
        <div className="st-gauge-wrap">
          <Gauge p={e.wp} />
          <b className="num st-big">{pct(e.wp, 1)}</b>
          <span className="st-faint">draft win chance · even start {pct(e.start_wp, 1)} {e.lane_edge >= 0 ? "+" : "−"} lane edge {Math.abs(e.lane_edge * 100).toFixed(1)} pts · {e.lanes_counted} lanes</span>
        </div>
        <div className="st-three">
          <h3 className="st-kicker">Three things to tell the team</h3>
          {says.slice(0, 3).map((s, i) => (
            <div className={`st-say ${s.tone}`} key={i} style={{ animationDelay: `${120 + i * 110}ms` }}>
              <span className="k">{i + 1}</span>
              <div><b>{s.title}</b><p>{s.detail}</p></div>
            </div>
          ))}
        </div>
      </div>
      {also.length > 0 && (
        <div className="st-also">
          <h3 className="st-kicker">Also worth knowing</h3>
          <ul>{also.map((a, i) => <li key={i}>{a}</li>)}</ul>
        </div>
      )}
      <div className="st-glance">
        <div className="st-row"><h3 className="st-kicker">The game at a glance</h3><button type="button" className="st-link" onClick={onStory}>Open the game story →</button></div>
        <MiniStory plan={plan} />
        <span className="st-faint">Gold: win chance if our plan works · dashed: even game · blue / red: who has more power spikes</span>
      </div>
      <details className="st-more"><summary>All win conditions</summary><WinConditions plan={plan} /></details>
    </div>
  );
}
