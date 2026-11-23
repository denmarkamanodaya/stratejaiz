import type { Frame } from "../services/api";
import { clock, gold, ROLE_LABEL } from "../lib/format";
import { ChampIcon } from "./Icons";

export interface Expectation {
  role: string; champion: string; first_r_s: number | null; r_n: number;
  first_roam_s: number | null; early_kills_per_game: number | null; player_n: number;
}

/** Their five players at the scrubbed minute, with what they usually do. */
export function EnemyCards({ frame, expectations }: { frame: Frame; expectations: Expectation[] }) {
  return (
    <div className="enemy-grid">
      {frame.theirs.map((c) => {
        const e = expectations.find((x) => x.role === c.role);
        return (
          <div className="card enemy" key={c.role}>
            <div className="who"><ChampIcon name={c.champion} size={32} /><span className="role">{ROLE_LABEL[c.role]}</span><b>{c.champion}</b></div>
            <div className="meta num">{c.level?.p50 != null && <>Lv {Math.round(c.level.p50)} · </>}{gold(c.gold?.p50)} (n {c.gold?.n ?? 0})</div>
            {e?.first_r_s != null && <div className="meta">First ultimate usually ~{clock(e.first_r_s)} (n {e.r_n})</div>}
            {e?.first_roam_s != null && <div className="meta">This player's first roam ~{clock(e.first_roam_s)} (n {e.player_n})</div>}
            {e?.early_kills_per_game != null && <div className="meta">Kills before 10:00: {e.early_kills_per_game} per game (n {e.player_n})</div>}
          </div>
        );
      })}
    </div>
  );
}
