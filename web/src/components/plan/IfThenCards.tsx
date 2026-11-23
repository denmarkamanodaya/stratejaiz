import { ACTION_LABEL, pct, signedPct } from "../../lib/format";
import { type IfThen, TRIGGER_LABEL } from "../../lib/plan";
import { N } from "../ui/N";

/** M4 trigger cards: what pros did next after a swing, and how the win chance moved on average. */
export function IfThenCards({ cards }: { cards: IfThen[] }) {
  return (
    <section className="panel">
      <div className="ph"><h2>If this happens, pros did that</h2><span className="meta">All pro games with the swing · options, not orders</span></div>
      <div className="gp-ifs">
        {cards.map((c) => (
          <div className="gp-if" key={c.trigger}>
            <span className="when">{TRIGGER_LABEL[c.trigger] ?? c.trigger}</span>
            <span>Next move: {c.next.map((x, i) => <span key={x.action}>{i > 0 && ", "}{ACTION_LABEL[x.action] ?? x.action} <b className="num">{pct(x.share)}</b></span>)}</span>
            <span className="meta">Average win-chance change after the swing: <b className={c.dwp_mean >= 0 ? "pos" : "neg"}>{signedPct(c.dwp_mean)}</b> <N n={c.n} lowData={c.low_data} /></span>
          </div>
        ))}
      </div>
    </section>
  );
}
