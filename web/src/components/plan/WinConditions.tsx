import type { GamePlan } from "../../services/api";
import { clock, pct, ROLE_LABEL } from "../../lib/format";
import { OBJ_LABEL } from "../../lib/markers";
import { windowText } from "../../lib/plan";
import { N } from "../ui/N";

type Kind = "edge" | "threat" | "window";
interface Card { kind: Kind; icon: string; title: string; body: React.ReactNode }

/** Read-first card: the draft estimate once, then the facts that decide the game, each with n. */
export function WinConditions({ plan }: { plan: GamePlan }) {
  const c = plan.conditions;
  const est = plan.estimate;
  const cards: Card[] = [];
  if (c.edges.length) {
    cards.push({ kind: "edge", icon: "+", title: `We are favoured in ${c.edges.map((l) => ROLE_LABEL[l.role]).join(", ")}`,
      body: c.edges.map((l, i) => <span key={l.role}>{i > 0 && " · "}{l.ours} vs {l.theirs} {pct(l.p_lane)} <N n={l.basis_games} /></span>) });
  } else {
    cards.push({ kind: "edge", icon: "=", title: "No lane where we are favoured", body: <>Lanes with 10+ games of basis: {c.lanes_counted} of 5.</> });
  }
  for (const t of c.their_comfort.slice(0, 2)) {
    cards.push({ kind: "threat", icon: "!", title: `Their ${t.champion} is a comfort pick`,
      body: <>{plan.their_team.name} is {t.wins}/{t.games} on {t.champion}, {t.edge >= 0 ? "+" : ""}{Math.round(t.edge * 100)} pts over other teams <N n={t.n} />.</> });
  }
  if (c.weak.length) {
    cards.push({ kind: "threat", icon: "!", title: `Lanes to hold: ${c.weak.map((l) => ROLE_LABEL[l.role]).join(", ")}`,
      body: c.weak.map((l, i) => <span key={l.role}>{i > 0 && " · "}{l.ours} vs {l.theirs} {pct(l.p_lane)} <N n={l.basis_games} /></span>) });
  }
  const { ours, theirs } = c.windows;
  cards.push({ kind: "window", icon: "⏱", title: ours.length ? `Our spike windows: ${windowText(ours)}` : "We never reach more spikes than them",
    body: <>Minutes where our comp reaches more item and level spikes. Theirs: {theirs.length ? windowText(theirs) : "none"}.</> });
  if (c.snowball) {
    const s = c.snowball;
    cards.push({ kind: "threat", icon: "!", title: s.lead_conversion >= 0.8 ? "They close out leads" : "They give leads back",
      body: <>When {plan.their_team.name} leads they win {pct(s.lead_conversion)}; they come back from behind {pct(s.comeback_rate)} <N n={s.lead_n} lowData={(s.lead_n ?? 0) < 10} label="led" /> <N n={s.behind_n} lowData={(s.behind_n ?? 0) < 10} label="behind" />.</> });
  }
  if (c.objective) {
    const o = c.objective;
    cards.push({ kind: "threat", icon: "◎", title: `They prioritise ${OBJ_LABEL[o.objective] ?? o.objective}`,
      body: <>They take the first one in {pct(o.their_first_rate)} of games{o.t != null && <>, usually at ~{clock(o.t)}</>} <N n={o.n} lowData={o.low_data} />.</> });
  }
  return (
    <section className="panel">
      <div className="ph"><h2>Win conditions</h2><span className="meta">Read this first. Every line comes from counted pro games.</span></div>
      <div className="gp-hero">
        <div className="gp-estimate">
          <span className="lbl">Draft win chance (estimate)</span>
          <span className="big num">{pct(est.wp, 1)}</span>
          <span className="meta">Even start {pct(est.start_wp, 1)} plus our lane edge ({est.lane_edge >= 0 ? "+" : ""}{(est.lane_edge * 100).toFixed(1)} pts over {est.lanes_counted} counted lanes). Same number as the Draft score.</span>
        </div>
        <div className="gp-conds">
          {cards.map((k) => (
            <div className={`gp-cond ${k.kind}`} key={k.title}>
              <span className="ic" aria-hidden="true">{k.icon}</span>
              <div><b>{k.title}</b><p>{k.body}</p></div>
            </div>
          ))}
        </div>
      </div>
    </section>
  );
}
