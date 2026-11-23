import type { Decision } from "../../services/api";
import { ACTION_LABEL, clock, pct, signedPct } from "../../lib/format";
import { ActionIcon } from "../ui/Icon";
import { N } from "../ui/N";

interface BestMovesProps { decision: Decision | null; t: number | null; now: number; loading: boolean; error: string | null }

const LOW_OPTION_N = 30; // options with fewer similar pro states are flagged (P7)

/** Ranked options at the nearest decision point and the pros' line from there. Options, not orders. */
export function BestMoves({ decision, t, now, loading, error }: BestMovesProps) {
  const title = t === null ? "Options" : `${now < t ? "Coming up" : "Options"} at ${clock(t)}`;
  return (
    <>
      <div className="ph"><h2>{title}{loading && <span className="status"> · updating…</span>}</h2><span className="lbl">Ranked by win chance</span></div>
      {error && <div className="error">{error}</div>}
      {!decision && !error && <div className="skeleton">Computing options…</div>}
      {decision && (
        <>
          <div className="moves">
            {decision.options.length === 0 && <div className="meta">No option has enough similar pro states here (n ≥ 15).</div>}
            {decision.options.map((o, i) => (
              <div className={`move${i === 0 ? " best" : ""}`} key={o.action}>
                <span className="rank" aria-label={`Option ${i + 1}`}>{i + 1}</span>
                <span className="aicon"><ActionIcon action={o.action} /></span>
                <div style={{ minWidth: 0 }}>
                  <b>{ACTION_LABEL[o.action] ?? o.action}</b>
                  <span className="sub">{pct(o.share_of_similar_teams)} of similar teams chose it · win after {pct(o.wp_after)} (90% {pct(o.ci90[0])}–{pct(o.ci90[1])})</span>
                </div>
                <span className={`dwp ${o.dwp >= 0 ? "pos" : "neg"}`}>{signedPct(o.dwp)}<small><N n={o.n} lowData={o.n < LOW_OPTION_N} /></small></span>
              </div>
            ))}
          </div>
          {decision.line.steps.length > 0 && (
            <div className="line-steps">
              <span className="lbl">Pros' line</span>
              {decision.line.steps.map((s, i) => (
                <span key={`${s.t}-${s.action}`} style={{ display: "contents" }}>
                  {i > 0 && <span aria-hidden="true">›</span>}
                  <span className="step" title={`${ACTION_LABEL[s.action] ?? s.action} (n ${s.n})`}><ActionIcon action={s.action} /><span className="num">{clock(s.t)}</span></span>
                </span>
              ))}
            </div>
          )}
          <div className="caveat">{decision.caveat} Options, not orders: the coach decides.</div>
        </>
      )}
    </>
  );
}
