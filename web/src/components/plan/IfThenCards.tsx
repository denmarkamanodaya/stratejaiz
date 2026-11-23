import { ACTION_LABEL, pct, signedPct } from "../../lib/format";
import { type IfThen, TRIGGER_LABEL } from "../../lib/plan";
import { N } from "../ui/N";

/** Next-move words for the opponent's own cards (fight follow-ups, D-118). */
const THEIR_NEXT: Record<string, string> = {
  tower: "take a tower", dragon: "take dragon", baron: "take Baron", inhibitor: "take an inhibitor", reset: "reset",
};

/** If/then cards: this opponent's own habits first (D-118), then what all pros did after a swing (M4). */
export function IfThenCards({ cards }: { cards: IfThen[] }) {
  return (
    <section className="panel">
      <div className="ph"><h2>If this happens, pros did that</h2><span className="meta">Their own games first, then all pro games with the swing · options, not orders</span></div>
      <div className="gp-ifs">
        {cards.map((c) => (
          <div className={`gp-if${c.scope === "them" ? " them" : ""}`} key={c.trigger}>
            <span className="when">{TRIGGER_LABEL[c.trigger] ?? c.trigger}</span>
            {c.scope === "them" ? (
              <>
                <span>Within 60 s they {c.next.map((x, i) => <span key={x.action}>{i > 0 && (i === c.next.length - 1 ? " or " : ", ")}{THEIR_NEXT[x.action] ?? x.action} <b className="num">{pct(x.share)}</b></span>)}</span>
                <span className="meta">From their own games <N n={c.n} lowData={c.low_data} /> · expect the follow-up, set up for it</span>
              </>
            ) : (
              <>
                <span>Next move: {c.next.map((x, i) => <span key={x.action}>{i > 0 && ", "}{ACTION_LABEL[x.action] ?? x.action} <b className="num">{pct(x.share)}</b></span>)}</span>
                <span className="meta">Average win-chance change after the swing: <b className={(c.dwp_mean ?? 0) >= 0 ? "pos" : "neg"}>{signedPct(c.dwp_mean ?? 0)}</b> <N n={c.n} lowData={c.low_data} /></span>
              </>
            )}
          </div>
        ))}
      </div>
    </section>
  );
}
