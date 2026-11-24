// Decision moments in Play the plan (D-140, docs/design/decision-moments-mock.html): the options
// side by side, their likely answer as a fork, what happens if the move lands or fails, and why
// it ranks first. Every number is the planner's (options, ranges, pro shares, reply outcomes).
import { ACTION_LABEL, pct, REPLY_LABEL } from "../../../lib/format";
import type { MapGeometry } from "../../../lib/map";
import type { Phase } from "../../../lib/plan";
import { moveOf } from "../../../lib/story";
import { svgPt } from "../../../lib/storyFrames";
import { useState } from "react";
import { N } from "../../ui/N";
import { octagonTrack } from "../../../lib/shapes";
import { OptionExplain } from "./OptionExplain";

export type Option = Phase["options"][number];
const TOP = 3;
const LOW_OPTION_N = 30; // the planner's own low-data line for options (lib/story)
const sgn = (v: number) => `${v >= 0 ? "+" : "−"}${Math.abs(v * 100).toFixed(1)}`;
const label = (a: string) => ACTION_LABEL[a] ?? a;

/** The phase's top options, best first (the planner already ranks them). */
export const topOptions = (phase: Phase): Option[] => phase.options.slice(0, TOP);

/** The option's 90% range as a change from the phase's start (ci90 is on the win chance). */
export const rangeOf = (o: Option, start: number): [number, number] => [(o.ci90[0] ?? o.wp_after) - start, (o.ci90[1] ?? o.wp_after) - start];

interface DecisionPanelProps { phase: Phase; pick: string; onPick: (action: string) => void }

/** Right-hand panel in decision mode: why, the option cards, the reply fork and the outcomes. */
export function DecisionPanel({ phase, pick, onPick }: DecisionPanelProps) {
  const opts = topOptions(phase);
  const start = phase.start_wp;
  const sel = opts.find((o) => o.action === pick) ?? opts[0];
  const [explain, setExplain] = useState(false);
  if (!sel) return null;
  const best = opts[0]!;
  const ranges = opts.map((o) => rangeOf(o, start));
  const lo = Math.min(0, ...ranges.map((r) => r[0])) - 0.01;
  const hi = Math.max(0.02, ...ranges.map((r) => r[1])) + 0.01;
  const X = (v: number) => ((v - lo) / (hi - lo)) * 100;
  const [slo, shi] = rangeOf(sel, start);
  return (
    <aside className="dp" aria-label="Decision">
      <div className="dp-why">
        {sel === best
          ? <><b>Why {label(sel.action).toLowerCase()}:</b> it adds the most win chance here ({sgn(sel.dwp)}, range {sgn(slo)} to {sgn(shi)}), and {pct(sel.share_of_similar_teams)} of pro teams in this spot took it.</>
          : <><b>{label(sel.action)}:</b> {sgn(sel.dwp)} on average{slo <= 0 ? ", but its range reaches below zero, so it could go either way" : ""}. {pct(sel.share_of_similar_teams)} of pro teams in this spot chose it.</>}
        {" "}<N n={sel.n} lowData={sel.n < LOW_OPTION_N} /> Options, not orders.
      </div>
      <div className="dp-opts">
        {opts.map((o, i) => {
          const [a, b] = ranges[i]!;
          return (
            <button key={o.action} type="button" className={`dp-opt${o.action === sel.action ? " on" : ""}`} aria-pressed={o.action === sel.action} onClick={() => onPick(o.action)}>
              <span className="dp-t"><b>{label(o.action)}{i === 0 && <span className="dp-tag best">best on average</span>}{a <= 0 && <span className="dp-tag maybe">could go either way</span>}</b>
                <span className="dp-dw" title={`90% range ${sgn(a)} to ${sgn(b)}`}><span className="axis" /><span className="zero" style={{ left: `${X(0)}%` }} />
                  <span className="rng" style={{ left: `${X(a)}%`, width: `${X(b) - X(a)}%` }} /><span className="pt" style={{ left: `${X(o.dwp)}%` }} /></span>
                <span className="dp-meta">pros in this spot chose it {pct(o.share_of_similar_teams)} · range {sgn(a)} to {sgn(b)} <N n={o.n} lowData={o.n < LOW_OPTION_N} /></span></span>
              <span className={`dp-v${o.dwp >= 0 ? " pos" : " neg"}`}><b className="num">{sgn(o.dwp)}</b><small>win chance</small></span>
            </button>
          );
        })}
      </div>
      <button type="button" className="st-link dp-how" onClick={() => setExplain(true)}>What do these numbers mean?</button>
      <ReplyFork option={sel} start={start} />
      <div className="dp-outs">
        <div className="dp-out ok"><span className="kicker">If it lands</span><b className="num">{pct(sel.wp_after, 1)}</b><small>{sgn(sel.dwp)} from {pct(start, 1)}</small></div>
        {sel.fail
          ? <div className="dp-out bad"><span className="kicker">If it fails</span><b className="num">{pct(sel.fail.wp, 1)}</b><small>{sel.fail.label}</small></div>
          : <div className="dp-out"><span className="kicker">If it fails</span><b className="num">–</b><small>no failure state for this move</small></div>}
      </div>
      {sel !== best && <button type="button" className="st-link dp-back" onClick={() => onPick(best.action)}>Back to the best option</button>}
      <OptionExplain phase={phase} option={sel} open={explain} onClose={() => setExplain(false)} />
    </aside>
  );
}

/** Their most likely replies to one move, and our win chance after each (also the trees' second step, D-149). */
export function ReplyFork({ option, start }: { option: Option; start: number }) {
  const replies = option.replies ?? [];
  if (!replies.length) return <p className="st-faint">No reply data for this move.</p>;
  const after = option.wp_after;
  const ys = replies.map((_, i) => 30 + i * (110 / Math.max(1, replies.length - 1 || 1)));
  return (
    <div className="dp-fork">
      <span className="kicker">Their likely answer to "{label(option.action)}"</span>
      <svg viewBox="0 0 420 170" role="img" aria-label="Their likely replies and our win chance after each">
        <text x="400" y="12" textAnchor="end" className="dp-fk-m">our win chance after</text>
        <path d={octagonTrack(52, 0, 14)} transform="translate(36 59)" className="dp-fk-c" />
        <text x="62" y="83" textAnchor="middle" className="dp-fk-big">{pct(after)}</text>
        <text x="62" y="98" textAnchor="middle" className="dp-fk-m">if it lands</text>
        {replies.map((r, i) => (
          <g key={r.reply}>
            <path d={`M88,85 C150,85 140,${ys[i]} 196,${ys[i]}`} fill="none" className="dp-fk-l" strokeWidth={1 + r.p * 9} />
            <text x="204" y={ys[i]! - 4} className="dp-fk-r">{REPLY_LABEL[r.reply] ?? r.reply}</text>
            <text x="204" y={ys[i]! + 11} className="dp-fk-m">{pct(r.p)} of the time · n {r.n}{r.n < 10 ? " · low data" : ""}</text>
            <text x="400" y={ys[i]! + 5} textAnchor="end" className={`dp-fk-big ${r.wp >= start ? "up" : "down"}`}>{pct(r.wp)}</text>
          </g>
        ))}
      </svg>
    </div>
  );
}

/** Map layer: every top option as an arrow (selected gold, others grey) with its change. */
export function OptionArrows({ phase, pick, g, side, jungler }: { phase: Phase; pick: string; g: MapGeometry; side: "blue" | "red"; jungler: [number, number] | null }) {
  const opts = topOptions(phase);
  const sel = opts.find((o) => o.action === pick) ?? opts[0];
  const els: React.ReactNode[] = [];
  opts.forEach((o) => {
    const m = moveOf(o.action, g, side);
    if (!m) return;
    const on = o === sel;
    const [x1, y1] = svgPt(g, m.from), [x2, y2] = svgPt(g, m.to);
    els.push(
      <g key={o.action} className={`oa${on ? " on" : ""}`}>
        <path d={`M${x1},${y1} Q${(x1 + x2) / 2 + 600},${(y1 + y2) / 2 - 900} ${x2},${y2}`} fill="none" markerEnd={`url(#oa-${on ? "gold" : "grey"})`} />
        <circle cx={x2} cy={y2} r={on ? 780 : 600} className="oa-pin" />
        <text x={x2} y={y2 + 160} textAnchor="middle" className="oa-v">{sgn(o.dwp)}</text>
        <text x={x2} y={y2 + (on ? 1350 : 1150)} textAnchor="middle" className="oa-l">{label(o.action)}</text>
      </g>,
    );
  });
  const top = sel?.replies?.[0];
  const target = sel ? moveOf(sel.action, g, side) : null;
  if (top && target && jungler) {
    const [x1, y1] = svgPt(g, jungler), [x2, y2] = svgPt(g, target.to);
    els.push(
      <g key="reply" className="oa-reply">
        <path d={`M${x1},${y1} Q${(x1 + x2) / 2 - 1200},${(y1 + y2) / 2} ${x2 - 500},${y2 - 500}`} fill="none" markerEnd="url(#oa-them)" />
        <text x={(x1 + x2) / 2 - 1300} y={(y1 + y2) / 2 - 200} className="oa-rl">{REPLY_LABEL[top.reply] ?? top.reply} {pct(top.p)}</text>
      </g>,
    );
  }
  return (
    <g className="oa-layer">
      <defs>{(["gold", "grey", "them"] as const).map((c) => <marker key={c} id={`oa-${c}`} viewBox="0 0 10 10" refX="8" refY="5" markerWidth="4" markerHeight="4" orient="auto"><path d="M0 0L10 5L0 10z" className={`oa-ah ${c}`} /></marker>)}</defs>
      {els}
    </g>
  );
}
