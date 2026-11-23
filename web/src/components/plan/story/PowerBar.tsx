// Play the plan v2 (D-133): team power as a tug-of-war, win chance as a gold marker, causes pop up.
import { pct } from "../../../lib/format";
import { InfoTip } from "../../ui/InfoTip";

export interface Cause { id: number; team: "ours" | "theirs"; text: string }

interface PowerBarProps {
  share: number; win: number; ours: { gold: number; level: number; spikes: number }; theirs: { gold: number; level: number; spikes: number };
  causes: Cause[]; usName: string; themName: string;
}

const ZOOM = 5; // full bar width = a 20-point power lead either way; small leads would be invisible at 1x
const toBar = (share: number) => Math.max(3, Math.min(97, 50 + (share - 0.5) * 100 * ZOOM / 2));
const TIP = "Team power adds gold (1 per 1,000), champion levels and power spikes reached, all from pro games with these champions (weights in Settings). The bar is zoomed: each end is a 20-point power lead. The gold dot below it is our win chance on the plan (0-100%, if each planned move succeeds).";

/** Power tug-of-war across the top of the stage. */
export function PowerBar({ share, win, ours, theirs, causes, usName, themName }: PowerBarProps) {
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
