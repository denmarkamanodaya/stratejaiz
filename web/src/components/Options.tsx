import type { Decision } from "../services/api";
import { ACTION_LABEL, clock, pct, signedPct } from "../lib/format";

interface OptionsProps { decision: Decision | null; t: number | null; loading: boolean; error: string | null }

/** Ranked options at the nearest decision point, plus the pros' line from there. Options, not orders. */
export function Options({ decision, t, loading, error }: OptionsProps) {
  return (
    <section className="panel">
      <div className="row">
        <h2>{t === null ? "Options" : `Options at ${clock(t)}`}</h2>
        <span className="meta">Ranked by Δ win chance in similar pro states. The coach decides.</span>
      </div>
      {t === null && <div className="meta">First decision point is at 6:00. Scrub forward.</div>}
      {error && <div className="error">{error}</div>}
      {loading && <div className="skeleton">Computing options…</div>}
      {decision && !loading && (
        <>
          <div className="opts">
            {decision.options.length === 0 && <div className="meta">No option has enough similar pro states here (n ≥ 15).</div>}
            {decision.options.map((o, i) => (
              <div className="opt" key={o.action}>
                <div className="meta">Option {i + 1}</div>
                <b>{ACTION_LABEL[o.action] ?? o.action}</b>
                <div className="line">
                  <span className={`d num ${o.dwp >= 0 ? "pos" : "neg"}`}>{signedPct(o.dwp)}</span> win chance in similar pro states
                  <span className="meta">(90% {pct(o.ci90[0])}–{pct(o.ci90[1])}, n {o.n})</span>
                  {o.n < 30 && <span className="chip low">low data</span>}
                </div>
                <div className="meta">{pct(o.share_of_similar_teams)} of similar teams chose this</div>
              </div>
            ))}
          </div>
          {decision.line.steps.length > 0 && (
            <div className="line" style={{ marginTop: 8 }}>
              Pros' line from here:
              {decision.line.steps.map((s) => (
                <span key={s.t} className="chip ok">{clock(s.t)} {ACTION_LABEL[s.action] ?? s.action} (n {s.n})</span>
              ))}
            </div>
          )}
          <div className="meta" style={{ marginTop: 6 }}>{decision.caveat}</div>
        </>
      )}
    </section>
  );
}
