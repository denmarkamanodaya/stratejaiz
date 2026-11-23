import { useEffect, useState } from "react";
import { ApiError, api, type ChampionTeams as Teams } from "../services/api";
import { pct } from "../lib/format";
import { TeamRecord } from "./ui/TeamRecord";

/** Drill-down under a Champions row: every team that picked the champion, most games first (D-101). */
export function ChampionTeams({ champion, patch }: { champion: string; patch: string | null }) {
  const [data, setData] = useState<Teams | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const ctrl = new AbortController();
    setData(null);
    api.championTeams(champion, patch, ctrl.signal)
      .then((d) => { setData(d); setError(null); })
      .catch((e) => { if (!ctrl.signal.aborted) setError(e instanceof ApiError ? e.message : String(e)); });
    return () => ctrl.abort();
  }, [champion, patch]);

  if (error) return <div className="champ-teams"><div className="error">{error}</div></div>;
  if (!data) return <div className="champ-teams"><span className="skeleton">Loading teams…</span></div>;
  return (
    <div className="champ-teams" aria-label={`Teams that picked ${champion}`}>
      <span className="lbl">{data.rows.length} teams picked {champion} · average win {pct(data.base_wr)} over {data.games} games</span>
      {data.rows.map((r) => (
        <div className="tteam" key={r.team_id}>
          <b>{r.team}</b>
          <TeamRecord wins={r.wins} picks={r.picks} shrunkWr={r.shrunk_wr} baseWr={r.base_wr} lowData={r.low_data} />
          <span className="tug" title={`Share of all ${champion} games: ${pct(r.picks / Math.max(1, data.games), 1)}`}>
            <i style={{ width: `${(r.picks / Math.max(1, data.games)) * 100}%` }} />
          </span>
        </div>
      ))}
    </div>
  );
}
