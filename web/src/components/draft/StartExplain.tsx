// How the draft chance's start is computed (D-145, D-146): the formula with this draft's numbers
// plugged in, why the other org is where it is, and the swapped-sides check. Engine numbers only.
import { pct } from "../../lib/format";
import type { S } from "../../services/api";

type Coach = S["CoachOut"];
const f2 = (v: number) => `${v >= 0 ? "+" : "−"}${Math.abs(v).toFixed(2)}`;
const p1 = (v: number) => (v * 100).toFixed(1);
const gap = (a: number, b: number) => { const d = (a - b) * 100; return `${d >= 0 ? "+" : "−"}${Math.abs(d).toFixed(1)} pts`; };

/** Drawer: formula, plugged-in terms, result, why the other org is lower, swap check. */
export function StartExplain({ coach, open, onClose }: { coach: Coach | null; open: boolean; onClose: () => void }) {
  const [us, them] = coach?.start_teams ?? [];
  const terms = coach?.start_terms;
  const ready = open && coach && us && them && terms;
  return (
    <>
      <div className={`drawer-scrim${open ? " on" : ""}`} onClick={onClose} aria-hidden="true" />
      <aside className={`drawer se${open ? " on" : ""}`} aria-label="How the start is computed" aria-hidden={!open}>
        <div className="drawer-h"><span className="kicker">How the start is computed</span><button type="button" className="iconbtn" onClick={onClose}>Close</button></div>
        {ready && coach!.start_coverage && !coach!.start_coverage.comparable && (
          <div className="se-body">
            <section className="se-box">
              <span className="kicker">Side only</span>
              <pre className="se-f">{`start = P_side            (team terms = 0)
linked = shared_opponents ≥ 2  OR  h2h_games ≥ 1`}</pre>
              <table className="se-t"><tbody>
                <tr><td>Shared opponents</td><td className="num">{coach!.start_coverage.shared_opponents}</td></tr>
                <tr><td>Head-to-head games</td><td className="num">{coach!.start_coverage.h2h_games}</td></tr>
                <tr><td>P_side · {us.side}</td><td className="num"><b>{pct(coach!.start_wp, 1)}</b></td></tr>
              </tbody></table>
              <span className="se-key">{us.team} and {them.team} have no common ground in the data, so their win rates come from separate fields and can't be compared. The start uses only the side.</span>
            </section>
            <section className="se-box">
              <span className="kicker">Result</span>
              <div className="se-split">
                <span className="us"><b className="num">{pct(coach!.start_wp, 1)}</b>{us.team} ({us.side})</span>
                <span className="them"><b className="num">{pct(coach!.their_view ?? 1 - coach!.start_wp, 1)}</b>{them.team} ({them.side})</span>
              </div>
              <span className="se-key">For reference, not used: {us.team} on {us.side} {us.wins}/{us.games} · {them.team} on {them.side} {them.wins}/{them.games}.</span>
            </section>
          </div>
        )}
        {ready && !(coach!.start_coverage && !coach!.start_coverage.comparable) && (
          <div className="se-body">
            <section className="se-box">
              <span className="kicker">Formula</span>
              <pre className="se-f">{`rate  = (W + K·L) / (G + K)          shrunk side record
start = σ( logit(P_side)
         + logit(rate_us)   − logit(L_us)
         + logit(1−rate_them) − logit(1−L_them) )`}</pre>
              <span className="se-key">W/G = team wins/games on that side · L = all teams' win rate on that side · K = games of L blended in · σ = logistic · used only when the teams are linked (2+ shared opponents or any head-to-head)</span>
            </section>

            <section className="se-box">
              <span className="kicker">This draft</span>
              <table className="se-t">
                <thead><tr><th>Team</th><th>Side</th><th className="num">W/G</th><th className="num">L</th><th className="num">K</th><th className="num">rate</th></tr></thead>
                <tbody>{[us, them].map((t) => (
                  <tr key={t.team}><td><b>{t.team}</b></td><td>{t.side}</td><td className="num">{t.wins}/{t.games}</td><td className="num">{p1(t.league)}%</td><td className="num">{t.k.toFixed(1)}</td><td className="num">{p1(t.rate)}%</td></tr>
                ))}</tbody>
              </table>
              <table className="se-t">
                <thead><tr><th>Term</th><th className="num">log-odds</th></tr></thead>
                <tbody>
                  <tr><td>logit(P_side) · {us.side} side {p1(coach!.side_wp ?? 0)}%</td><td className="num">{f2(terms!.side)}</td></tr>
                  <tr><td>{us.team}: logit({p1(us.rate)}%) − logit({p1(us.league)}%)</td><td className="num up">{f2(terms!.ours)}</td></tr>
                  <tr><td>{them.team}: logit({p1(1 - them.rate)}%) − logit({p1(1 - them.league)}%)</td><td className="num down">{f2(terms!.theirs)}</td></tr>
                  <tr className="se-sum"><td>sum → σ</td><td className="num">{f2(terms!.total)} → <b>{pct(coach!.start_wp, 1)}</b></td></tr>
                </tbody>
              </table>
            </section>

            <section className="se-box">
              <span className="kicker">Result</span>
              <div className="se-split">
                <span className="us"><b className="num">{pct(coach!.start_wp, 1)}</b>{us.team} ({us.side})</span>
                <span className="them"><b className="num">{pct(coach!.their_view ?? 1 - coach!.start_wp, 1)}</b>{them.team} ({them.side})</span>
              </div>
              <span className="se-key">One game, one number: the two always sum to 100%.</span>
            </section>

            <section className="se-box">
              <span className="kicker">Why {them.team} is at {pct(coach!.their_view ?? 1 - coach!.start_wp, 0)}</span>
              <table className="se-t">
                <tbody>
                  <tr><td>Side</td><td>{them.side} start {p1(1 - (coach!.side_wp ?? 0.5))}% vs {us.side} {p1(coach!.side_wp ?? 0.5)}%</td></tr>
                  <tr><td>{us.team} vs its side</td><td className="num">{p1(us.raw ?? us.rate)}% vs {p1(us.league)}% = {gap(us.raw ?? us.rate, us.league)}</td></tr>
                  <tr><td>{them.team} vs its side</td><td className="num">{p1(them.raw ?? them.rate)}% vs {p1(them.league)}% = {gap(them.raw ?? them.rate, them.league)}</td></tr>
                </tbody>
              </table>
              <span className="se-key">Both records beat their side's average; {us.team}'s margin is larger, and {us.team} has the {us.side} side. Same rule for both, no team-specific input.</span>
            </section>

            {coach!.start_swapped != null && (
              <section className="se-box">
                <span className="kicker">Fairness check · swap sides</span>
                <div className="se-split">
                  <span className="us"><b className="num">{pct(coach!.start_swapped, 1)}</b>{us.team} ({them.side})</span>
                  <span className="them"><b className="num">{pct(1 - coach!.start_swapped, 1)}</b>{them.team} ({us.side})</span>
                </div>
                <span className="se-key">Same formula with sides swapped: the side and each team's record on that side drive the number.</span>
              </section>
            )}

            {coach!.start_coverage && <span className="se-key">Linked by {coach!.start_coverage.shared_opponents} shared opponents and {coach!.start_coverage.h2h_games} head-to-head games.</span>}
            <span className="se-key">Not included: patch filter, roster changes, strength of each league, draft (lanes add once both teams pick, from 10+ games).</span>
          </div>
        )}
      </aside>
    </>
  );
}
