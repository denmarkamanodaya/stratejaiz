// Play the plan v2 (D-133, D-134): power = win chance from the expected gold gap (trained model),
// the plan's win chance as a gold marker, causes pop up.
import { pct } from "../../../lib/format";
import { InfoTip } from "../../ui/InfoTip";

export interface Cause { id: number; team: "ours" | "theirs"; text: string }

interface PowerBarProps {
  /** V2 (D-141): the bar shows the plan's win chance; power becomes a "draft scaling" line. */
  planFirst?: boolean;
  share: number; win: number; ours: { gold: number; level: number; spikes: number }; theirs: { gold: number; level: number; spikes: number };
  causes: Cause[]; usName: string; themName: string;
}

const toBar = (share: number) => Math.max(2, Math.min(98, share * 100));
const TIP = "Power is our win chance from the expected gold gap: the trained win model, given the clock and how much gold pro games with these champions usually have by then. Levels and spikes are listed for reference. The gold dot below is our win chance on the plan, if each planned move succeeds.";

/** Power tug-of-war across the top of the stage. */
export function PowerBar({ planFirst = false, share, win, ours, theirs, causes, usName, themName }: PowerBarProps) {
  if (planFirst) return <PlanBar win={win} share={share} ours={ours} theirs={theirs} causes={causes} usName={usName} themName={themName} />;
  const side = (who: "us" | "them", s: number, p: typeof ours) => (
    <div className={`pw-side ${who}`}>
      <span className="kicker">{who === "us" ? usName : themName} power</span>
      <b className="num">{pct(s, 0)}</b>
      <small className="num">gold {(p.gold / 1000).toFixed(1)}k · lvl {p.level.toFixed(1)} · {p.spikes} spikes</small>
    </div>
  );
  return (
    <section className="pw" aria-label="Team power">
      {side("us", share, ours)}
      <div className="pw-tug">
        <div className="pw-causes" aria-live="polite">
          {causes.map((c) => <span key={c.id} className={`pw-cause ${c.team === "ours" ? "us" : "them"}`} style={{ left: c.team === "ours" ? "24%" : "76%" }}>{c.text}</span>)}
        </div>
        <div className="pw-bar"><div className="pw-fill" style={{ width: `${toBar(share)}%` }} /></div>
        <div className="pw-mid" />
        <div className="pw-wtrack" aria-hidden="true"><span style={{ left: "50%" }} className="pw-w50" /></div>
        <div className="pw-wp" style={{ left: `${win * 100}%` }} title={`Win chance on the plan ${pct(win, 1)}`}><i /><small className="num">win {pct(win, 1)}</small></div>
        <span className="pw-tip"><InfoTip label="About team power" text={TIP} /></span>
      </div>
      {side("them", 1 - share, theirs)}
    </section>
  );
}

const SCALE_TIP = "From pro games with these champions, before any decision: which comp usually has more gold by now, and the win model's chance from that gold gap alone. It shows which comp grows stronger if nothing else happens; it does not follow the plan's moves.";
const PLAN_TIP = "Our win chance if the plan's moves land, from the trained win model and planner. It moves at each decision; on a decision, previewing an option moves it too. Optimistic: it assumes each move succeeds.";

/** The plan's win chance as the main bar, with draft scaling as a secondary line (D-141). */
function PlanBar({ win, share, ours, theirs, causes, usName, themName }: Omit<PowerBarProps, "planFirst">) {
  const gap = ours.gold - theirs.gold;
  const who = Math.abs(gap) < 150 ? null : gap > 0 ? usName : themName;
  return (
    <section className="pw pw-plan" aria-label="Win chance on the plan">
      <div className="pw-side us"><span className="kicker">{usName}</span><b className="num">{pct(win, 1)}</b><small>win chance on the plan</small></div>
      <div className="pw-tug">
        <div className="pw-causes" aria-live="polite">
          {causes.map((c) => <span key={c.id} className={`pw-cause ${c.team === "ours" ? "us" : "them"}`} style={{ left: c.team === "ours" ? "24%" : "76%" }}>{c.text}</span>)}
        </div>
        <div className="pw-bar"><div className="pw-fill" style={{ width: `${Math.max(2, Math.min(98, win * 100))}%` }} /></div>
        <div className="pw-mid" />
        <span className="pw-tip"><InfoTip label="About the win chance on the plan" text={PLAN_TIP} /></span>
        <div className="pw-scale">
          <span className={who === usName ? "us-c" : who ? "them-c" : ""}>Draft scaling:</span>{" "}
          {who ? `${who === usName ? "our" : "their"} comp usually has +${(Math.abs(gap) / 1000).toFixed(1)}k gold by now` : "both comps usually even in gold by now"}
          {" "}(win model {pct(share)} from gold alone) · lvl {ours.level.toFixed(1)} vs {theirs.level.toFixed(1)} · spikes {ours.spikes} vs {theirs.spikes}
          {" "}<InfoTip label="About draft scaling" text={SCALE_TIP} />
        </div>
      </div>
      <div className="pw-side them"><span className="kicker">{themName}</span><b className="num">{pct(1 - win, 1)}</b><small>their chance</small></div>
    </section>
  );
}
