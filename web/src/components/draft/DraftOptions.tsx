import { ChampIcon } from "../Icons";
import { pct, ROLE_LABEL, ROLES } from "../../lib/format";
import type { BanOption, PickOption, Role } from "../../services/api";

const low = (isLow: boolean) => (isLow ? <span className="chip low">low data</span> : null);

function PickRow({ o }: { o: PickOption }) {
  const why = [
    o.vs && o.p_win != null ? `Lane vs ${o.vs}: ${pct(o.p_win)} (n ${o.n})` : null,
    o.player_n ? `our ${ROLE_LABEL[o.role]}: ${o.player_n} games, ${pct(o.player_wr ?? 0)} WR` : `not in our ${ROLE_LABEL[o.role]}'s pool`,
  ].filter(Boolean).join(" · ");
  return (
    <div className="db-opt">
      <ChampIcon name={o.champion} size={40} />
      <div><b>{o.champion}</b> <span className="meta">{ROLE_LABEL[o.role]} · {o.source}</span>
        <div className="db-why">{why} {low(o.low_data)}</div></div>
      <div className="num db-score pos" title="Lane win chance vs their laner (M2)">{o.p_win != null ? pct(o.p_win) : "–"}</div>
    </div>
  );
}

function BanRow({ o, game }: { o: BanOption; game: number }) {
  const why = [
    o.player ? `${o.player} (${ROLE_LABEL[o.role ?? ""] ?? o.role}): ${o.n} games, ${pct(o.wr ?? 0)} WR` : null,
    o.prior > 0 ? `${pct(o.prior)} of their game-${game} picks` : null,
  ].filter(Boolean).join(" · ");
  return (
    <div className="db-opt">
      <ChampIcon name={o.champion} size={40} />
      <div><b>{o.champion}</b> {o.role && <span className="meta">{ROLE_LABEL[o.role]}</span>}
        <div className="db-why">{why || "From their draft priors"} {o.player ? low(o.low_data) : null}</div></div>
      <div className="num db-score" title="Ban priority score (comfort + draft prior)">{o.score.toFixed(2)}</div>
    </div>
  );
}

interface DraftOptionsProps {
  picks: PickOption[];
  bans: BanOption[];
  role: Role;
  onRole: (r: Role) => void;
  enemyKnown: boolean;
  game: number;
  loading: boolean;
}

/** Pick options for one of our roles and ban options against their unlocked comfort picks. */
export function DraftOptions({ picks, bans, role, onRole, enemyKnown, game, loading }: DraftOptionsProps) {
  return (
    <section className="db-opts">
      <div className="panel">
        <div className="row"><h2>Pick options: our {ROLE_LABEL[role]}{loading && <span className="status"> · updating…</span>}</h2>
          <div className="db-roles">{ROLES.map((r) => (
            <button key={r} type="button" className={`db-rbtn${r === role ? " on" : ""}`} aria-pressed={r === role} onClick={() => onRole(r)}>{ROLE_LABEL[r]}</button>
          ))}</div></div>
        <div className="db-optlist">
          {picks.map((o) => <PickRow key={o.champion} o={o} />)}
          {picks.length === 0 && <span className="meta">No unlocked options for this role.</span>}
        </div>
        <p className="meta">{enemyKnown ? "Sorted by lane win chance vs their picked laner (M2), pairs with 10+ pro games first."
          : "Their laner for this role isn't picked yet, so options follow our player's unlocked pool."} Ranked from pro history; the coach decides.</p>
      </div>
      <div className="panel">
        <div className="row"><h2>Ban options</h2><span className="meta">Their best unlocked picks</span></div>
        <div className="db-optlist">
          {bans.map((o) => <BanRow key={o.champion} o={o} game={game} />)}
          {bans.length === 0 && <span className="meta">Nothing left to suggest.</span>}
        </div>
        <p className="meta">Score blends their players' unlocked comfort picks with their draft priors for game {game}.</p>
      </div>
    </section>
  );
}
