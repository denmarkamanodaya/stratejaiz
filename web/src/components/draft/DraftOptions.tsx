import { Portrait } from "../Icons";
import { N } from "../ui/N";
import { TeamRecord } from "../ui/TeamRecord";
import { pct, ROLE_LABEL, ROLES } from "../../lib/format";
import type { BanOption, PickOption, Role } from "../../services/api";

function PickRow({ o, rank }: { o: PickOption; rank: number }) {
  const why = [
    o.vs && o.p_win != null ? `vs ${o.vs}` : null,
    o.player_n ? `our ${ROLE_LABEL[o.role]}: ${o.player_n} games, ${pct(o.player_wr ?? 0)} WR` : `not in our ${ROLE_LABEL[o.role]}'s pool`,
    o.source,
  ].filter(Boolean).join(" · ");
  return (
    <div className={`db-opt${rank === 1 ? " best" : ""}`}>
      <span className="rank">{rank}</span>
      <Portrait name={o.champion} />
      <div style={{ minWidth: 0 }}><b>{o.champion}</b> <span className="lbl">{ROLE_LABEL[o.role]}</span><div className="db-why">{why}</div></div>
      <span className="dwp pos" title="Lane win chance vs their laner (M2)">{o.p_win != null ? pct(o.p_win) : "–"}<small><N n={o.n} lowData={o.low_data} /></small></span>
    </div>
  );
}

function BanCard({ o, max, game, theirName }: { o: BanOption; max: number; game: number; theirName: string }) {
  const priority = Math.round((o.score / (max || 1)) * 100);
  const title = [o.player ? `${o.player} (${ROLE_LABEL[o.role ?? ""] ?? o.role}): ${o.n} games, ${pct(o.wr ?? 0)} WR` : null,
    o.prior > 0 ? `${pct(o.prior)} of their game-${game} picks` : null].filter(Boolean).join(" · ");
  return (
    <div className="ban" title={title || "From their draft priors"}>
      <Portrait name={o.champion} side="them" />
      <b>{o.champion}</b>
      <span className="meter"><i style={{ width: `${priority}%` }} /></span>
      <span className="lbl">Priority {priority}{o.role ? ` · ${ROLE_LABEL[o.role]}` : ""}</span>
      {o.player ? <N n={o.n} lowData={o.low_data} /> : <span className="n">prior {pct(o.prior)}</span>}
      {o.team_picks > 0 && o.team_wr != null && o.base_wr != null && (
        <span className="meta" title={`${theirName}'s record when they pick ${o.champion}`}>
          {theirName}: <TeamRecord wins={o.team_wins} picks={o.team_picks} shrunkWr={o.team_wr} baseWr={o.base_wr} lowData={o.team_low_data} />
        </span>
      )}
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
  theirName: string;
}

/** Pick options for one of our roles and ban options against their unlocked comfort picks. */
export function DraftOptions({ picks, bans, role, onRole, enemyKnown, game, loading, theirName }: DraftOptionsProps) {
  const max = Math.max(0, ...bans.map((b) => b.score));
  return (
    <section className="db-opts">
      <div className="panel">
        <div className="ph"><h2>Pick options · {ROLE_LABEL[role]}{loading && <span className="status"> · updating…</span>}</h2>
          <div className="seg" role="group" aria-label="Role for pick options">{ROLES.map((r) => (
            <button key={r} type="button" aria-pressed={r === role} onClick={() => onRole(r)}>{ROLE_LABEL[r]}</button>
          ))}</div></div>
        <div className="db-optlist">
          {picks.map((o, i) => <PickRow key={o.champion} o={o} rank={i + 1} />)}
          {picks.length === 0 && <span className="meta">No unlocked options for this role.</span>}
        </div>
        <div className="caveat">{enemyKnown ? "Sorted by lane win chance vs their picked laner (M2), pairs with 10+ pro games first."
          : "Their laner for this role isn't picked yet, so options follow our player's unlocked pool."} Ranked from pro history; the coach decides.</div>
      </div>
      <div className="panel">
        <div className="ph"><h2>Ban options</h2><span className="lbl">Their best unlocked picks</span></div>
        <div className="bans">
          {bans.map((o) => <BanCard key={o.champion} o={o} max={max} game={game} theirName={theirName} />)}
          {bans.length === 0 && <span className="meta">Nothing left to suggest.</span>}
        </div>
        <div className="caveat">Priority blends their players' unlocked comfort picks, their draft priors for game {game} and their team record on the champion
          (win rate pulled toward the champion's average over 10 games). What pros did, not a must-ban.</div>
      </div>
    </section>
  );
}
