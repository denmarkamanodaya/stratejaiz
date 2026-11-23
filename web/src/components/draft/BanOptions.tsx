import { Portrait } from "../Icons";
import { N } from "../ui/N";
import { TeamRecord } from "../ui/TeamRecord";
import { pct, ROLE_LABEL } from "../../lib/format";
import type { BanOption } from "../../services/api";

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

/** Ban options against this opponent: priority meter, team record and n per card. */
export function BanOptions({ bans, game, theirName, loading }: { bans: BanOption[]; game: number; theirName: string; loading: boolean }) {
  const max = Math.max(0, ...bans.map((b) => b.score));
  return (
    <div className="panel">
      <div className="ph"><h2>Ban options{loading && <span className="status"> · updating…</span>}</h2><span className="lbl">Their best unlocked picks</span></div>
      <div className="bans">
        {bans.map((o) => <BanCard key={o.champion} o={o} max={max} game={game} theirName={theirName} />)}
        {bans.length === 0 && <span className="meta">Nothing left to suggest.</span>}
      </div>
      <div className="caveat">Priority blends their players' unlocked comfort picks, their draft priors for game {game} and their team record on the champion
        (win rate pulled toward the champion's average over 10 games). What pros did, not a must-ban.</div>
    </div>
  );
}
