// What the option numbers mean (D-149, story-redesign mock C): the selected option's numbers plugged
// into the planner's formula, their answers with the expected win chance after, and how a move
// moves the plan curve. Engine numbers only (planner options, M1 and M7); options, not orders.
import { ACTION_LABEL, pct, REPLY_LABEL } from "../../../lib/format";
import type { Phase } from "../../../lib/plan";
import type { Option } from "./DecisionPanel";

const pts = (v: number) => `${v >= 0 ? "+" : "−"}${Math.abs(v * 100).toFixed(1)}`;

interface OptionExplainProps { phase: Phase; option: Option; open: boolean; onClose: () => void }

/** Drawer: formula with this option's numbers, their answers, and the effect on the plan. */
export function OptionExplain({ phase, option, open, onClose }: OptionExplainProps) {
  const now = option.wp_after - option.dwp; // the planner's win chance at the decision (M1)
  const replies = option.replies ?? [];
  const pSum = replies.reduce((s, r) => s + r.p, 0);
  const expected = pSum ? replies.reduce((s, r) => s + r.p * r.wp, 0) / pSum : null;
  const name = ACTION_LABEL[option.action] ?? option.action;
  const [lo, hi] = [(option.ci90[0] ?? option.wp_after) - now, (option.ci90[1] ?? option.wp_after) - now];
  return (
    <>
      <div className={`drawer-scrim${open ? " on" : ""}`} onClick={onClose} aria-hidden="true" />
      <aside className={`drawer se${open ? " on" : ""}`} aria-label="What the numbers mean" aria-hidden={!open}>
        <div className="drawer-h"><span className="kicker">What the numbers mean · {name}</span><button type="button" className="iconbtn" onClick={onClose}>Close</button></div>
        {open && (
          <div className="se-body">
            <section className="se-box">
              <span className="kicker">Formula</span>
              <pre className="se-f">{`win now     = M1(game state at the decision)
Δ win(a)    = DR average, over the 300 most similar pro moments
              at the same clock, of each team's change in win chance
              over the next 3 min if it did a (the game result when
              the game ended sooner)                (percentage points)
if it lands = win now + Δ win(a)`}</pre>
              <span className="se-key">DR = doubly robust: a model of what happens after each move, corrected for the moves teams actually picked (M7), so a popular move isn't flattered because strong teams pick it.</span>
            </section>
            <section className="se-box">
              <span className="kicker">This option at {Math.floor(phase.decision_s / 60)}:{String(phase.decision_s % 60).padStart(2, "0")}</span>
              <table className="se-t"><tbody>
                <tr><td>Win now</td><td className="num">{pct(now, 1)}</td></tr>
                <tr><td>Value if we {name.toLowerCase()} (“if it lands”)</td><td className="num">{pct(option.wp_after, 1)}</td></tr>
                <tr className="se-sum"><td>Δ win</td><td className="num"><b>{pts(option.dwp)}</b></td></tr>
                <tr><td>90% range (resampling whole series)</td><td className="num">{pts(lo)} to {pts(hi)}</td></tr>
                <tr><td>Similar moments where a team did it (n)</td><td className="num">{option.n}</td></tr>
                <tr><td>Pros in this spot who chose it (M7)</td><td className="num">{pct(option.share_of_similar_teams)}</td></tr>
              </tbody></table>
              <span className="se-key">{lo <= 0 ? "The low end of the range is at or below 0, so this one could go either way." : "The whole range is above 0."} Options under 15 similar moments are not shown.</span>
            </section>
            {replies.length > 0 && (
              <section className="se-box">
                <span className="kicker">Their answer, and our win chance after</span>
                <table className="se-t">
                  <thead><tr><th>Their answer</th><th className="num">how often</th><th className="num">win after</th><th className="num">share × win</th></tr></thead>
                  <tbody>
                    {replies.map((r) => (
                      <tr key={r.reply}><td>{REPLY_LABEL[r.reply] ?? r.reply} <span className="st-faint">n {r.n}</span></td><td className="num">{pct(r.p)}</td><td className="num">{pct(r.wp)}</td><td className="num">{((r.p / (pSum || 1)) * r.wp * 100).toFixed(1)}</td></tr>
                    ))}
                    {expected != null && <tr className="se-sum"><td>Expected after their answer</td><td className="num">{pct(pSum)}</td><td /><td className="num">{pct(expected, 1)}</td></tr>}
                  </tbody>
                </table>
                <span className="se-key">How often = their own habit in similar spots (M7 for their team, rescaled to the answers shown). Win after = the win model (M1) on the state after our move and their answer. It can differ from “if it lands” ({pct(option.wp_after, 1)}): that one averages what pros' games did next, this one projects each answer with the model.</span>
              </section>
            )}
            <section className="se-box">
              <span className="kicker">How it moves the plan</span>
              <span className="se-key">On the story chart the curve rises by the chosen move's Δ win after its decision time ({pct(now, 1)} → {pct(option.wp_after, 1)} here), and later moves in the same phase build on it. Each phase (laning, mid, late) is planned from an even game at its own decision time (or from the what-if state), so the curve starts over at 15:00 and 26:00: the value at the end is the late phase's plan, not a chain of every move. A what-if replans from that state, so its path splits off from that minute. What pros in similar spots did and how often it worked, not a promise.</span>
            </section>
          </div>
        )}
      </aside>
    </>
  );
}
