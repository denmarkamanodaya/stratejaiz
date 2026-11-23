import type { Duels, GamePlan, Insight, InsightsOut } from "../../services/api";
import { clock, pct, ROLE_LABEL } from "../../lib/format";
import { OBJ_LABEL } from "../../lib/markers";
import { InsightStory } from "../story/InsightStory";
import { Portrait } from "../Icons";
import { N } from "../ui/N";
import { useTip } from "./motion";
import { RoleIcon } from "../ui/RoleIcon";
import type { Role } from "../../services/api";

interface Habit { t: number; label: string; detail: string; n: number | null }

/** Their objective habits on one clock line (objective windows, Herald drop, their Baron). */
function HabitClock({ plan }: { plan: GamePlan }) {
  const { show, hide, node } = useTip();
  const habits: Habit[] = [];
  for (const p of plan.phases) {
    for (const tm of p.timings) {
      if (tm.kind === "objective") habits.push({ t: tm.t, label: OBJ_LABEL[tm.objective ?? ""] ?? tm.objective ?? "", detail: tm.their_first_rate != null ? `first ${pct(tm.their_first_rate)}` : "", n: tm.n });
      if (tm.kind === "drop") habits.push({ t: tm.t, label: "Herald drop", detail: `${tm.lane} ${pct(tm.share)}`, n: tm.n });
    }
  }
  for (const b of plan.story) if (b.kind === "baron") habits.push({ t: b.t, label: "Their Baron", detail: `first ${pct(b.p)}`, n: b.n ?? null });
  habits.sort((a, b) => a.t - b.t);
  const X = (s: number) => 40 + (Math.min(2100, s) / 2100) * 640;
  return (
    <div className="op-clock">
      <svg viewBox="0 0 700 186" role="img" aria-label="Their objective habits by the clock">
        <line x1={40} x2={680} y1={86} y2={86} stroke="var(--line)" strokeWidth={2} />
        {plan.phases.map((p, i) => (
          <g key={p.key}>
            {i > 0 && <line x1={X(p.from_s)} x2={X(p.from_s)} y1={6} y2={170} stroke="var(--line)" />}
            <text x={X(p.from_s) + 4} y={14} className="st-phase-name">{p.name.toUpperCase()}</text>
          </g>
        ))}
        {habits.map((h, i) => {
          const tier = i % 4; // four label rows so nearby habits never overlap
          const up = tier % 2 === 0;
          const y = [52, 120, 24, 148][tier]!;
          return (
            <g key={`${h.t}${h.label}`} className="st-mark" style={{ animationDelay: `${200 + i * 70}ms` }}
              onMouseMove={(e) => show(e, <><b>~{clock(h.t)} · {h.label}</b><br />{h.detail}{h.n != null && ` · n ${h.n}`}</>)} onMouseLeave={hide}>
              <line x1={X(h.t)} x2={X(h.t)} y1={86} y2={y} stroke="var(--line)" />
              <circle cx={X(h.t)} cy={86} r={7} fill="var(--them)" />
              <text x={X(h.t)} y={up ? y - 4 : y + 14} textAnchor="middle" className="st-mark-label">{h.label}</text>
              <text x={X(h.t)} y={up ? y + 10 : y + 28} textAnchor="middle" className="st-mark-small">{h.detail}</text>
            </g>
          );
        })}
        {[0, 10, 20, 30].map((m) => <text key={m} x={X(m * 60)} y={184} textAnchor="middle" className="st-tick">{m}:00</text>)}
      </svg>
      {node}
    </div>
  );
}

interface OpponentPageProps {
  insights: InsightsOut | null; plan: GamePlan; duels: Duels | null; theirs: { role: string; champion: string }[];
  onOpen: (i: Insight) => void; onAll: () => void; map: React.ReactNode;
}

/** Step 1 · Opponent (D-122): the scouting story (ranked insights), their habits by the clock, who they
 *  play, and their map habits; every number opens its evidence. */
export function OpponentPage({ insights, plan, duels, theirs, onOpen, onAll, map }: OpponentPageProps) {
  return (
    <div className="st-page">
      <span className="st-kicker">Step 1 · Opponent</span>
      <InsightStory data={insights} onOpen={onOpen} onAll={onAll} allLabel="All opponent evidence" />
      <div className="op-grid">
        <div className="st-page" style={{ gap: 26 }}>
          <section className="st-section"><h2 className="st-h2">Their game, by the clock</h2><HabitClock plan={plan} /></section>
          <section className="st-section">
            <h2 className="st-h2">Who they play</h2>
            <div className="op-roster">
              {theirs.map((p) => {
                const d = duels?.duels.find((x) => x.role === p.role)?.theirs;
                return (
                  <div key={p.role}>
                    <span className="st-kicker">{ROLE_LABEL[p.role]}</span>
                    <span style={{ display: "flex", alignItems: "center", gap: 8 }}><Portrait name={p.champion} side="them" size={28} /><b>{d?.player ?? p.champion}</b></span>
                    <span className="st-faint">{p.champion}{d ? <> · <N n={d.games} lowData={d.low_data} /> games</> : null}</span>
                  </div>
                );
              })}
            </div>
          </section>
        </div>
        <div className="st-mapcol">{map}</div>
      </div>
    </div>
  );
}

const DUEL_LABEL: Record<string, string> = { cs: "CS", gold: "Gold", damage: "Damage", vision: "Vision", kp: "Kill part.", deaths: "Deaths" };
const DUEL_SHOWN = ["cs", "kp", "deaths", "vision"];

/** One metric against the role average: bar from the centre line, green when better for them. */
function DuelBar({ metric, rel }: { metric: string; rel: number | null | undefined }) {
  if (rel == null) return null;
  const better = metric === "deaths" ? rel < 0 : rel > 0; // fewer deaths is better
  const w = Math.min(50, Math.abs(rel) * 125); // ±40% fills the half
  return (
    <span className="sr-duel" title={`${DUEL_LABEL[metric]} ${rel >= 0 ? "+" : "−"}${Math.abs(Math.round(rel * 100))}% vs the role average`}>
      <span className="sr-dl">{DUEL_LABEL[metric]}</span>
      <span className="sr-track"><span className="sr-mid" /><i style={{ [rel >= 0 ? "left" : "right"]: "50%", width: `${w}%`, background: better ? "var(--good)" : "var(--them)" }} /></span>
      <span className="num sr-dv">{rel >= 0 ? "+" : "−"}{Math.abs(Math.round(rel * 100))}%</span>
    </span>
  );
}

/** Scout zone roster (D-123): who they play by role icon, each player's duel against the role average,
 *  and the Build Lab for their champion. */
export function ScoutRoster({ theirs, duels, mostPlayed, onLab, onReport }: {
  theirs: { role: string; champion: string }[]; duels: Duels | null;
  /** Their most-played champion per role with its record (D-131), to compare with the comp set here. */
  mostPlayed: Record<string, { champion: string; wins: number; games: number }> | null;
  onLab: (champion: string, role: Role) => void; onReport: () => void;
}) {
  return (
    <section className="sr">
      <div className="st-row"><h3 className="st-h2">Their comp in this match</h3><button type="button" className="st-link" onClick={onReport}>Full scouting report →</button></div>
      <div className="sr-rows">
        {theirs.map((p) => {
          const d = duels?.duels.find((x) => x.role === p.role)?.theirs;
          return (
            <div key={p.role} className="sr-row">
              <RoleIcon role={p.role} />
              <Portrait name={p.champion} side="them" size={34} />
              <span className="sr-who"><b>{d?.player ?? "—"}</b><small>{p.champion}{d ? <> · player games <N n={d.games} lowData={d.low_data} /></> : null}</small>
                {mostPlayed?.[p.role] && <small className="v2-best">Most played: {mostPlayed[p.role]!.champion} {mostPlayed[p.role]!.wins}/{mostPlayed[p.role]!.games}</small>}</span>
              <span className="sr-duels">{d ? DUEL_SHOWN.map((m) => <DuelBar key={m} metric={m} rel={d.metrics.find((x) => x.metric === m)?.rel} />) : <span className="st-faint">No player record</span>}</span>
              <button type="button" className="iconbtn" onClick={() => onLab(p.champion, p.role as Role)}>Build lab</button>
            </div>
          );
        })}
      </div>
      <p className="st-faint">Bars: each player against the average pro in that role (green = better for them, fewer deaths counts as better).</p>
    </section>
  );
}
