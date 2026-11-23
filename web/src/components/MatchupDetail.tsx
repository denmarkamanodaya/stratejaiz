import { useEffect, useState } from "react";
import { ApiError, api, type MatchupDetail as Detail } from "../services/api";
import { pct } from "../lib/format";
import { Portrait } from "./Icons";
import { N } from "./ui/N";

/** One head-to-head expanded: per-patch split and both sides' most-picked champions (D-103). */
export function MatchupDetail({ teamId, oppId, patch }: { teamId: string; oppId: string; patch: string | null }) {
  const [d, setD] = useState<Detail | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const ctrl = new AbortController();
    setD(null);
    api.orgMatchup(teamId, oppId, patch, ctrl.signal)
      .then((x) => { setD(x); setError(null); })
      .catch((e) => { if (!ctrl.signal.aborted) setError(e instanceof ApiError ? e.message : String(e)); });
    return () => ctrl.abort();
  }, [teamId, oppId, patch]);

  if (error) return <div className="h2h-detail"><div className="error">{error}</div></div>;
  if (!d) return <div className="h2h-detail"><span className="skeleton">Loading matchup…</span></div>;
  const s = d.summary;
  return (
    <div className="h2h-detail">
      <div className="h2h-facts">
        <span>First dragon {pct(s.first_dragon_rate)}</span><span>First Baron {pct(s.first_baron_rate)}</span>
        <span>Kills / deaths per game {s.kills_per_game?.toFixed(1)} / {s.deaths_per_game?.toFixed(1)}</span><N n={s.games} lowData={s.low_data} />
      </div>
      <div className="grid3">
        <div>
          <span className="lbl">By patch</span>
          {d.per_patch.map((p) => (
            <div className="h2h-patch" key={p.patch}><span>Patch {p.patch}</span><span className="num">{p.wins}–{p.games - p.wins}</span><N n={p.games} /></div>
          ))}
        </div>
        <div>
          <span className="lbl">This org's picks vs {d.opp}</span>
          <div className="pp">{d.our_champions.map((c) => (
            <span className="c" key={c.champion}><Portrait name={c.champion} />{c.champion}<span className="n">{c.wins}/{c.picks}</span></span>
          ))}</div>
        </div>
        <div>
          <span className="lbl">{d.opp}'s picks in this matchup</span>
          <div className="pp">{d.their_champions.map((c) => (
            <span className="c" key={c.champion}><Portrait name={c.champion} side="them" />{c.champion}<span className="n">{c.wins}/{c.picks}</span></span>
          ))}</div>
        </div>
      </div>
    </div>
  );
}
