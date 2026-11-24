// If/then as decision trees (D-149, story-redesign mock B): pick a moment, read what came next.
// Root = the moment (n, average win-chance change, when it usually happens); branches = the top
// follow-ups, thickness = how often; leaves = share, n and the win chance 3 minutes later; a red tick
// = how often this opponent did the same follow-up. Clicking one of our follow-ups opens the second
// step: their likely answer at that point of the plan (the planner's reply data). Engine numbers only.
import { useState } from "react";
import { ACTION_LABEL, clock, pct, signedPts } from "../../lib/format";
import { type IfThen, type Phase, TRIGGER_LABEL } from "../../lib/plan";
import { N } from "../ui/N";
import { ReplyFork } from "./story/DecisionPanel";
import { chamferBox } from "../../lib/shapes";

/** Next-move words for the opponent's own cards (fight follow-ups, D-118). */
const THEIR_NEXT: Record<string, string> = {
  tower: "Take a tower", dragon: "Take dragon", baron: "Take Baron", inhibitor: "Take an inhibitor", reset: "Reset",
};
const LANES = ["bot", "top", "mid"] as const;
type Lane = (typeof LANES)[number];

const labelOf = (c: IfThen) => (TRIGGER_LABEL[c.trigger] ?? c.trigger).replace(/^If /, "");
const moveOf = (c: IfThen, a: string) => (c.scope === "them" ? THEIR_NEXT[a] ?? a : ACTION_LABEL[a] ?? a);
const groupOf = (c: IfThen) =>
  c.scope === "them" ? "Their habits · their games" : c.trigger.startsWith("gold_") ? "Gold swings · all pros"
    : c.trigger.includes("dragon") ? "Objectives · all pros" : "Early lanes · all pros";
const GROUPS = ["Their habits · their games", "Gold swings · all pros", "Objectives · all pros", "Early lanes · all pros"];

/** The phase whose window holds clock `s` (seconds). */
const phaseAt = (phases: readonly Phase[], s: number) => phases.find((p) => s >= p.from_s && s < p.to_s) ?? phases[phases.length - 1];

interface IfThenTreeProps { cards: IfThen[]; phases: readonly Phase[]; their: string }

/** Moment picker plus one tree (or a good-vs-bad pair per lane). */
export function IfThenTree({ cards, phases, their }: IfThenTreeProps) {
  const [view, setView] = useState<"one" | "pair">("one");
  const [sel, setSel] = useState(cards[0]?.trigger ?? "");
  const [lane, setLane] = useState<Lane>("bot");
  const [open, setOpen] = useState<number | null>(null);
  const card = cards.find((c) => c.trigger === sel) ?? cards[0];
  if (!card) return <p className="st-faint">No if/then data.</p>;
  const kill = cards.find((c) => c.trigger === `kill_${lane}_before_10`);
  const death = cards.find((c) => c.trigger === `death_${lane}_before_10`);
  return (
    <div className="ift">
      <div className="ift-view" role="group" aria-label="View">
        <button type="button" aria-pressed={view === "one"} onClick={() => setView("one")}>One tree</button>
        <button type="button" aria-pressed={view === "pair"} onClick={() => setView("pair")}>Compare good vs bad</button>
      </div>
      {view === "one" ? (
        <div className="ift-grid">
          <div className="ift-pick">
            {GROUPS.map((g) => {
              const list = cards.filter((c) => groupOf(c) === g);
              if (!list.length) return null;
              return (
                <div className="ift-group" key={g}>
                  <span className="st-kicker">{g}</span>
                  {list.map((c) => (
                    <button key={c.trigger} type="button" className="ift-trig" aria-pressed={c.trigger === card.trigger} onClick={() => { setSel(c.trigger); setOpen(null); }}>
                      <i className={c.scope === "them" ? "them" : "us"} /><span>{labelOf(c)}</span>
                      {c.dwp_mean == null ? <N n={c.n} lowData={c.low_data} /> : <b className={`num ${c.dwp_mean >= 0 ? "pos" : "neg"}`}>{signedPts(c.dwp_mean)}</b>}
                    </button>
                  ))}
                </div>
              );
            })}
          </div>
          <div className="ift-canvas">
            <Tree card={card} their={their} open={open} onOpen={card.scope === "them" ? undefined : setOpen} />
            <p className="ift-read">{readOf(card, their)}</p>
            {card.scope === "them"
              ? <p className="st-faint">These are their moves, so there is no next step of ours to open.</p>
              : <SecondStep card={card} phases={phases} open={open} />}
          </div>
        </div>
      ) : (
        <div className="ift-pairwrap">
          <div className="ift-view" role="group" aria-label="Lane">
            <span className="st-kicker">Lane</span>
            {LANES.map((l) => <button key={l} type="button" aria-pressed={l === lane} onClick={() => setLane(l)}>{l[0]!.toUpperCase() + l.slice(1)}</button>)}
          </div>
          <div className="ift-pair">
            {kill && <div className="ift-canvas"><span className="st-kicker">Good · {labelOf(kill)}</span><Tree card={kill} their={their} open={null} compact /></div>}
            {death && <div className="ift-canvas"><span className="st-kicker">Bad · {labelOf(death)}</span><Tree card={death} their={their} open={null} compact /></div>}
          </div>
        </div>
      )}
    </div>
  );
}

function readOf(c: IfThen, their: string): string {
  const top = c.next[0];
  if (!top) return "";
  if (c.scope === "them") return `Expect: after they ${labelOf(c).replace(/^they /, "")}, ${their} ${moveOf(c, top.action).toLowerCase()} ${pct(top.share)} of the time within 60 s (their games, n ${c.n}). Set up for that follow-up.`;
  return `How teams answered: ${moveOf(c, top.action).toLowerCase()} was the most common follow-up (${pct(top.share)}). Average win-chance change after the moment: ${signedPts(c.dwp_mean ?? 0)} (n ${c.n}). What pros did and how often, not proof it works.`;
}

interface TreeProps { card: IfThen; their: string; open: number | null; onOpen?: ((i: number) => void) | undefined; compact?: boolean }

/** One trigger as an SVG tree. */
function Tree({ card, their, open, onOpen, compact = false }: TreeProps) {
  const them = card.scope === "them";
  const tone = them ? "them" : "us";
  const rx = 16, ry = 150, rw = 230, rh = 92;
  const lx = 450, lw = 300, lh = 70, gap = 18;
  const total = card.next.length * lh + Math.max(0, card.next.length - 1) * gap;
  const top = ry - total / 2;
  // Best = highest win-after as shown (whole %); a tie keeps the more common follow-up.
  const wins = card.next.map((x) => (x.win_after == null ? -1 : Math.round(x.win_after * 100)));
  const best = them ? 0 : wins.reduce((bi, v, i) => (v > wins[bi]! ? i : bi), 0);
  const sx = (s: number) => rx + 10 + (Math.min(s, 2100) / 2100) * (rw - 20);
  return (
    <svg viewBox="0 0 770 300" className={`ift-tree ${tone}`} role="img" aria-label={`Tree: ${labelOf(card)}`}>
      <path d={chamferBox(rx, ry - rh / 2, rw, rh, 12)} className="ift-root" />
      <text x={rx + 14} y={ry - 24} className="ift-k">{them ? `IF · ${their.toUpperCase()}'S GAMES` : "IF · ALL PROS"}</text>
      <foreignObject x={rx + 14} y={ry - 18} width={rw - 24} height={40}><div className="ift-root-l">{labelOf(card)}</div></foreignObject>
      <text x={rx + 14} y={ry + 36} className="ift-m">{card.dwp_mean == null ? `n ${card.n}` : `Δ win ${signedPts(card.dwp_mean)} · n ${card.n}`}{card.low_data ? " · low data" : ""}</text>
      {card.when && (
        <g>
          <line x1={rx + 10} x2={rx + rw - 10} y1={ry + rh / 2 + 20} y2={ry + rh / 2 + 20} className="ift-strip" />
          <rect x={sx(card.when[0]!)} y={ry + rh / 2 + 16} width={Math.max(4, sx(card.when[2]!) - sx(card.when[0]!))} height={8} className="ift-band" />
          <circle cx={sx(card.when[1]!)} cy={ry + rh / 2 + 20} r={4} className="ift-dot" />
          <text x={rx + 10} y={ry + rh / 2 + 40} className="ift-m">usually {clock(card.when[1]!)} (half between {clock(card.when[0]!)}–{clock(card.when[2]!)})</text>
        </g>
      )}
      {card.next.map((x, i) => {
        const ly = top + i * (lh + gap) + lh / 2;
        const w = Math.max(2, x.share * 26);
        const tw = x.their_share != null ? Math.max(2, x.their_share * 26) : 0;
        const clickable = !!onOpen && !compact;
        return (
          <g key={x.action}>
            <path d={`M${rx + rw},${ry} C${rx + rw + 90},${ry} ${lx - 90},${ly} ${lx},${ly}`} className="ift-br" strokeWidth={w} />
            <text x={(rx + rw + lx) / 2} y={(ry + ly) / 2 - w / 2 - 4} textAnchor="middle" className="ift-share">{pct(x.share)}</text>
            {x.their_share != null && card.their_n > 0 && (
              <g>
                <line x1={lx - 34} x2={lx - 34} y1={ly - tw / 2 - 3} y2={ly + tw / 2 + 3} className="ift-tick" />
                <text x={lx - 40} y={ly < ry - 4 ? ly - tw / 2 - 6 : ly + tw / 2 + 15} textAnchor="end" className="ift-tick-l">{their} {pct(x.their_share)}</text>
              </g>
            )}
            <g className={`ift-leaf${clickable ? " click" : ""}${open === i ? " on" : ""}${i === best ? " best" : ""}`}
              {...(clickable ? { role: "button", tabIndex: 0, onClick: () => onOpen(i), onKeyDown: (e: React.KeyboardEvent) => { if (e.key === "Enter") onOpen(i); } } : {})}>
              <path d={chamferBox(lx, ly - lh / 2, lw, lh, 10)} />
              {i === best && <text x={lx + lw - 12} y={ly - lh / 2 + 15} textAnchor="end" className="ift-best">{them ? "MOST LIKELY" : "BEST ON AVERAGE"}</text>}
              <text x={lx + 14} y={ly - 6} className="ift-name">{moveOf(card, x.action)}</text>
              <text x={lx + 14} y={ly + 13} className="ift-m">{pct(x.share)} of {them ? "their won fights" : "these moments"}{x.n != null ? ` · n ${x.n}` : ""}{x.n != null && x.n < 10 ? " · low data" : ""}</text>
              {them
                ? <text x={lx + lw - 12} y={ly + 26} textAnchor="end" className="ift-m">within 60 s</text>
                : x.win_after != null && <text x={lx + lw - 12} y={ly + 26} textAnchor="end" className="ift-win">win after {pct(x.win_after)}</text>}
            </g>
          </g>
        );
      })}
    </svg>
  );
}

/** The second step: at the plan's point nearest this moment, their likely answer to the follow-up. */
function SecondStep({ card, phases, open }: { card: IfThen; phases: readonly Phase[]; open: number | null }) {
  if (open == null) return <p className="st-faint ift-hint">Click a follow-up to see their likely answer and our win chance after it.</p>;
  const x = card.next[open];
  const phase = card.when ? phaseAt(phases, card.when[1]!) : phases[0];
  const opt = x && phase?.options.find((o) => o.action === x.action);
  if (!x || !phase) return null;
  if (!opt) return <p className="st-faint ift-hint">The planner has no reply data for {(ACTION_LABEL[x.action] ?? x.action).toLowerCase()} at {clock(phase.decision_s)} (too few similar pro moments).</p>;
  return (
    <div className="ift-step">
      <span className="st-kicker">Then · at {clock(phase.decision_s)} ({phase.name.toLowerCase()}), after “{ACTION_LABEL[x.action] ?? x.action}”</span>
      <ReplyFork option={opt} start={phase.start_wp} />
    </div>
  );
}
