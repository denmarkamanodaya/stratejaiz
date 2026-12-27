import { useEffect, useState } from "react";
import { pct } from "../../lib/format";
import { ApiError, api, type DraftShift as Shift } from "../../services/api";
import { Portrait } from "../Icons";
import { N } from "../ui/N";

interface DraftShiftProps {
  team: string;
  /** The game being drafted now; its column is outlined. */
  gameNumber: number;
  /** Champions already played in this series: struck through, they cannot come back. */
  locked: Set<string>;
}

type Row = { champion: string; value: string };

function Rows({ rows, locked, empty }: { rows: Row[]; locked: Set<string>; empty: string }) {
  if (!rows.length) return <span className="meta">{empty}</span>;
  return rows.map((r) => (
    <div key={r.champion} className={`dsh-row${locked.has(r.champion) ? " gone" : ""}`} title={locked.has(r.champion) ? `${r.champion} is locked in this series` : r.champion}>
      <Portrait name={r.champion} side="them" size={30} locked={locked.has(r.champion)} />
      <span>{r.champion}</span><span className="num">{r.value}</span>
    </div>
  ));
}

/** How the opponent's draft changes from game 1 to game 5 of a Fearless series (D-160). */
export function DraftShift({ team, gameNumber, locked }: DraftShiftProps) {
  const [shift, setShift] = useState<Shift | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    const ctrl = new AbortController();
    setShift(null);
    setError(null);
    api.draftShift(team, ctrl.signal).then(setShift)
      .catch((e) => { if (!ctrl.signal.aborted) setError(e instanceof ApiError ? e.message : String(e)); });
    return () => ctrl.abort();
  }, [team]);

  if (error) return <div className="error" role="alert">{error}</div>;
  if (!shift) return <div className="panel skeleton">Reading their series…</div>;
  const move = (c: Shift["more_late"][number]): Row => ({
    champion: c.champion, value: `${c.early_n}/${shift.early_games} to ${c.late_n}/${shift.late_games}`,
  });
  return (
    <section className="panel">
      <div className="ph"><h2>How {shift.team} draft in each game</h2><span className="lbl">Fearless series · all patches</span></div>
      <div className="dsh-games">
        {shift.games.map((g) => (
          <div key={g.game_number} className={`dsh-game${g.game_number === gameNumber ? " current" : ""}`}>
            <div className="dsh-head"><b>Game {g.game_number}</b><N n={g.games} lowData={g.low_data} /></div>
            <span className="kicker">Most picked</span>
            <Rows locked={locked} empty="No games yet" rows={g.picks.map((p) => ({ champion: p.champion, value: `${p.n}/${p.games}` }))} />
            <span className="kicker">Most banned</span>
            <Rows locked={locked} empty="No games yet" rows={g.bans.map((p) => ({ champion: p.champion, value: `${p.n}/${p.games}` }))} />
            {g.main_share != null && <span className="meta">{pct(g.main_share)} of picks come from their 10 most-picked champions</span>}
          </div>
        ))}
      </div>
      {shift.late_games > 0 && (
        <div className="dsh-moves">
          <div><span className="kicker">Picked more in games 3 to 5 <N n={shift.late_games} lowData={shift.low_data} /></span>
            <Rows locked={locked} empty="No repeated rise" rows={shift.more_late.map(move)} /></div>
          <div><span className="kicker">Picked less in games 3 to 5 <N n={shift.late_games} lowData={shift.low_data} /></span>
            <Rows locked={locked} empty="No repeated drop" rows={shift.less_late.map(move)} /></div>
        </div>
      )}
      <div className="caveat">Games picked or banned / games played. A champion can drop late because it was already used earlier in the series.
        Struck through = locked in this series. What they did and how often, not a prediction.</div>
    </section>
  );
}
