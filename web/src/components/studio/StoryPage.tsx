import type { GamePlan } from "../../services/api";
import { ACTION_LABEL, clock, signedPct } from "../../lib/format";
import { type Phase, phaseGoal } from "../../lib/plan";
import { IfThenCards } from "../plan/IfThenCards";
import { PhaseColumns } from "../plan/PhaseColumns";
import { N } from "../ui/N";
import { StoryChart } from "./StoryChart";

interface StoryPageProps {
  plan: GamePlan; current: string; t: number; scenario: string; loading: boolean;
  onPhase: (p: Phase) => void; onScenario: (key: string) => void; onPlay: () => void; children?: React.ReactNode;
}

/** Game story (D-121): one chart for the whole game, the focused phase's goal and best move, what-if
 *  switches, the if/then cards, and the full phase detail and minute detail on demand. */
export function StoryPage({ plan, current, t, scenario, loading, onPhase, onScenario, onPlay, children }: StoryPageProps) {
  return (
    <div className="st-page">
      <div className="st-row st-head2">
        <div><h2 className="st-h2">The game, minute by minute</h2><p className="st-muted">Hover anything for its numbers. Click a phase to focus it.</p></div>
        <button type="button" className="st-play" onClick={onPlay}>▶ Play the plan</button>
      </div>
      <div className="st-whatif" role="group" aria-label="What if">
        <span className="st-kicker">What if</span>
        {plan.scenarios.map((s) => (
          <button key={s.key} type="button" aria-pressed={s.key === scenario} onClick={() => onScenario(s.key)}>{s.label}</button>
        ))}
        {loading && <span className="st-faint">updating…</span>}
      </div>
      <StoryChart plan={plan} current={current} t={t} onPhase={onPhase} />
      <div className="st-legendline">
        <span><i style={{ background: "var(--gold)" }} />win chance if our plan works</span>
        <span><i style={{ background: "var(--muted)" }} />even game</span>
        <span><i style={{ background: "var(--us)" }} />we have more spikes</span>
        <span><i style={{ background: "var(--them)" }} />they do</span>
        <span>◆ our decision · ● their objective habit · ▲ danger</span>
      </div>
      <div className="st-focus">
        {plan.phases.map((p) => {
          const best = p.options[0];
          const run = p.options[1];
          return (
            <button type="button" key={p.key} className={`st-col${p.key === current ? " on" : ""}`} onClick={() => onPhase(p)}>
              <span className="st-kicker">{p.name} · {clock(p.from_s)}–{p.key === "late" ? "end" : clock(p.to_s)}{p.scenario_applied && " · what-if"}</span>
              <span className="st-goal">{phaseGoal(p)}</span>
              {best && <span className="st-move">◆ {ACTION_LABEL[best.action] ?? best.action} at {clock(p.decision_s)}<b className="pos">{signedPct(best.dwp)}</b> <N n={best.n} lowData={best.n < 30} /></span>}
              {run && <span className="st-faint">Runner-up: {ACTION_LABEL[run.action] ?? run.action} {signedPct(run.dwp)}</span>}
            </button>
          );
        })}
      </div>
      <section className="st-section">
        <h3 className="st-kicker">If this happens, pros did that</h3>
        <IfThenCards cards={plan.if_then} />
      </section>
      <details className="st-more"><summary>Full phase detail (all options, key timings, danger, gold check)</summary><PhaseColumns phases={plan.phases} current={current} onSelect={onPhase} /></details>
      {children}
    </div>
  );
}
