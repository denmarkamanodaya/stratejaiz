import { useState } from "react";
import type { Duels } from "../../services/api";
import { pct, ROLE_LABEL } from "../../lib/format";
import { laneFacts, laneHeadline, type LanePlan } from "../../lib/plan";
import { ItemIcon, Portrait } from "../Icons";
import { N } from "../ui/N";
import { useMounted } from "./motion";
import { RoleIcon } from "../ui/RoleIcon";

const LABEL: Record<string, string> = { cs: "CS / min", gold: "Gold / min", damage: "Damage / min", vision: "Vision / min", kp: "Kill part.", deaths: "Deaths / game" };
const VERDICT = { push: "Push", even: "Even", survive: "Survive" } as const;
type Side = NonNullable<Duels["duels"][number]["ours"]>;

const show = (k: string, v: number | null | undefined) =>
  v == null ? "–" : k === "kp" ? `${Math.round(v * 100)}%` : k === "gold" || k === "damage" ? Math.round(v).toLocaleString() : v.toFixed(k === "vision" || k === "deaths" ? 2 : 1);

/** Dot plot: each metric as % from the role average, our player blue and theirs red on one shared axis. */
function Dumbbell({ ours, theirs }: { ours: Side | null | undefined; theirs: Side | null | undefined }) {
  const on = useMounted(`${ours?.player_id}-${theirs?.player_id}`);
  const metrics = (ours ?? theirs)?.metrics ?? [];
  const H = metrics.length * 36 + 34;
  const SPAN = 0.4;
  const x = (r: number | null | undefined) => 150 + ((Math.max(-SPAN, Math.min(SPAN, r ?? 0)) + SPAN) / (2 * SPAN)) * 380;
  return (
    <svg className="st-dumb" viewBox={`0 0 800 ${H}`} role="img" aria-label="Player duel against the role average">
      <line x1={x(0)} x2={x(0)} y1={6} y2={H - 22} stroke="var(--muted)" />
      <text x={x(0)} y={H - 6} textAnchor="middle" className="st-tick">role average</text>
      <text x={x(-SPAN)} y={H - 6} className="st-tick">−40%</text>
      <text x={x(SPAN)} y={H - 6} textAnchor="end" className="st-tick">+40%</text>
      {metrics.map((m, i) => {
        const a = ours?.metrics[i];
        const b = theirs?.metrics[i];
        const y = 22 + i * 36;
        return (
          <g key={m.metric}>
            <text x={0} y={y + 4} className="st-dumb-label">{LABEL[m.metric]}</text>
            <line x1={x(a?.rel)} x2={x(b?.rel)} y1={y} y2={y} stroke="var(--line)" strokeWidth={4} strokeLinecap="round" className="st-move-line" opacity={on ? 1 : 0} />
            {a?.rel != null && <circle cx={x(0)} cy={y} r={7} fill="var(--us)" className="st-dot" style={{ transform: `translateX(${on ? x(a.rel) - x(0) : 0}px)` }} />}
            {b?.rel != null && <circle cx={x(0)} cy={y} r={7} fill="var(--them)" className="st-dot" style={{ transform: `translateX(${on ? x(b.rel) - x(0) : 0}px)` }} />}
            <text x={572} y={y + 4} className="st-dumb-num"><tspan fill="var(--us)">{show(m.metric, a?.value)}</tspan>  vs  <tspan fill="var(--them)">{show(m.metric, b?.value)}</tspan>  <tspan fill="var(--muted)">role {show(m.metric, m.role_avg)}</tspan></text>
          </g>
        );
      })}
    </svg>
  );
}

interface LanesPageProps { lanes: LanePlan[]; duels: Duels | null; scope: "all" | "champion"; onScope: (s: "all" | "champion") => void; onLab: (lane: LanePlan) => void }

/** Lanes (D-121): a lane ladder (our lane win chance against the centre line); a lane opens the player
 *  duel as a dot plot, what to tell the player, and the build. */
export function LanesPage({ lanes, duels, scope, onScope, onLab }: LanesPageProps) {
  const on = useMounted(lanes);
  const [open, setOpen] = useState<string | null>(null);
  const pos = (p: number) => `${((Math.max(0.3, Math.min(0.7, p)) - 0.3) / 0.4) * 100}%`;
  return (
    <div className="st-page">
      <div className="st-row st-head2">
        <div><h2 className="st-h2">Who wins each lane</h2><p className="st-muted">The dot is our lane win chance; right of centre is ours. Click a lane for the player duel.</p></div>
        <span className="st-pills" role="group" aria-label="Duel games">
          <button type="button" aria-pressed={scope === "all"} onClick={() => onScope("all")}>All their games</button>
          <button type="button" aria-pressed={scope === "champion"} onClick={() => onScope("champion")}>On this champion</button>
        </span>
      </div>
      {duels && duels.standouts.length > 0 && (
        <p className="st-muted st-stand">Stand-outs: {duels.standouts.map((s, i) => (
          <span key={`${s.team}${s.role}${s.metric}`}>{i > 0 && " · "}<b className={s.team === "theirs" ? "them-c" : "us-c"}>{s.team === "theirs" ? "their" : "our"} {ROLE_LABEL[s.role]}</b> {LABEL[s.metric]?.toLowerCase()} {s.rel != null ? `${s.rel >= 0 ? "+" : "−"}${Math.abs(Math.round(s.rel * 100))}%` : ""} <N n={s.games} /></span>
        ))}</p>
      )}
      <div className="st-ladder">
        {lanes.map((l, i) => {
          const isOpen = open === l.role;
          const colour = !l.counted ? "var(--muted)" : l.style === "push" ? "var(--us)" : l.style === "survive" ? "var(--them)" : "var(--muted)";
          const duel = duels?.duels.find((d) => d.role === l.role);
          const p = on ? l.p_lane : 0.5;
          return (
            <div key={l.role} className={`st-lane${isOpen ? " open" : ""}`} style={{ animationDelay: `${i * 70}ms` }}>
              <button type="button" className="st-rung" aria-expanded={isOpen} onClick={() => setOpen(isOpen ? null : l.role)}>
                <span className="st-role"><RoleIcon role={l.role} /></span>
                <span className="st-who"><Portrait name={l.ours} size={32} /><span>{l.ours}<small>{duel?.ours?.player ?? ""}</small></span></span>
                <span className="st-tug">
                  <span className="axis" />
                  <span className="bar" style={{ left: p >= 0.5 ? "50%" : pos(p), width: `calc(${p >= 0.5 ? pos(p) : "50%"} - ${p >= 0.5 ? "50%" : pos(p)})`, background: p >= 0.5 ? "var(--us)" : "var(--them)" }} />
                  <span className="mid" />
                  <span className="dot" style={{ left: pos(p), background: colour }} />
                </span>
                <span className="st-who r"><span>{l.theirs}<small>{duel?.theirs?.player ?? ""}</small></span><Portrait name={l.theirs} side="them" size={32} /></span>
                <span className="st-rung-build" aria-label={`${l.ours} core build`}>{l.core ? l.core.items.slice(0, 3).map((it) => <ItemIcon key={it} name={it} />) : null}</span>
                <span className="st-verdict" style={{ color: colour }}>{l.counted ? VERDICT[l.style] : "No basis"}<small className="num">{pct(l.p_lane)} <N n={l.basis_games} lowData={!l.counted} label="basis" /></small></span>
              </button>
              {isOpen && (
                <div className="st-drawer">
                  <div>
                    <h3 className="st-kicker">Player duel{duel?.ours && duel.theirs ? ` · ${duel.ours.player} vs ${duel.theirs.player}` : ""}</h3>
                    {duel ? <Dumbbell ours={duel.ours} theirs={duel.theirs} /> : <p className="st-faint">Loading…</p>}
                    {duel && <p className="st-faint">{duel.ours ? <>{duel.ours.player}: <N n={duel.ours.games} lowData={duel.ours.low_data} /></> : null} {duel.theirs ? <> · {duel.theirs.player}: <N n={duel.theirs.games} lowData={duel.theirs.low_data} /></> : null} {scope === "champion" ? "· on this champion" : ""}</p>}
                  </div>
                  <div className="st-tell">
                    <h3 className="st-kicker">Tell {duel?.ours?.player ?? "the player"}</h3>
                    <p className="st-goal">{laneHeadline(l)}</p>
                    <ul>{laneFacts(l).map((f) => <li key={f.text}>{f.text} <N n={f.n} lowData={f.lowData} /></li>)}</ul>
                    <h3 className="st-kicker">Build</h3>
                    <div className="st-build">
                      {l.core ? l.core.items.map((it) => <ItemIcon key={it} name={it} />) : <span className="st-faint">No core build with enough games.</span>}
                      {l.core && <span className="st-faint">won {Math.round(l.core.win_rate * 100)}% <N n={l.core.n} lowData={l.core.low_data} /></span>}
                    </div>
                    {l.situational.map((s) => <p key={s.item} className="st-faint">+ {s.item}: {s.why} <N n={s.n} /></p>)}
                    <button type="button" className="iconbtn" onClick={() => onLab(l)}>Their {l.theirs} build · our answer</button>
                  </div>
                </div>
              )}
            </div>
          );
        })}
      </div>
    </div>
  );
}
