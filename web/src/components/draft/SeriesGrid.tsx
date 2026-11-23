import { ChampIcon } from "../Icons";
import { bansOf, type GameDraft, ownerOf, ORDER, picksOf, type Side } from "../../lib/draft";
import { ROLE_LABEL } from "../../lib/format";

interface SeriesGridProps {
  series: GameDraft[];
  ourName: string;
  theirName: string;
  onResult: (game: number, result: GameDraft["result"]) => void;
  onRemoveLast: () => void;
}

function SideStrip({ draft, side, team }: { draft: GameDraft; side: Side; team: string }) {
  const who = draft.ourSide === side ? "ours" : "theirs";
  const bans = draft.slots.flatMap((s, i) => (s && ORDER[i]!.kind === "ban" && ownerOf(draft, i) === who ? [s.champion] : []));
  return (
    <div className={`db-side ${side}`}>
      <span className="db-lbl">{team} · {side} side</span>
      <div className="db-strip">
        {bans.map((c) => <span className="db-tile ban" key={c} title={`${c} (banned)`}><ChampIcon name={c} size={36} /><span>ban</span></span>)}
        <span className="db-sep" />
        {picksOf(draft, who).map((p) => (
          <span className={`db-tile ${side}`} key={p.champion} title={`${p.champion} (locked for the rest of the series)`}>
            <ChampIcon name={p.champion} size={36} locked /><span className="db-lock">🔒</span>
            <span>{p.role ? ROLE_LABEL[p.role] : p.champion}</span>
          </span>
        ))}
      </div>
    </div>
  );
}

/** Earlier games of the series: bans and picks per side; picks are locked by hard Fearless. */
export function SeriesGrid({ series, ourName, theirName, onResult, onRemoveLast }: SeriesGridProps) {
  const locked = series.reduce((n, g) => n + picksOf(g, "ours").length + picksOf(g, "theirs").length, 0);
  return (
    <section className="panel">
      <div className="row">
        <h2>Series so far</h2>
        <span className="meta"><span className="chip lock">🔒 {locked} locked</span> Picks lock for the rest of the series; bans do not.</span>
      </div>
      {series.length === 0 && <p className="meta">No finished games yet. Draft game 1 below, then press “Finish game”; its picks lock for later games.</p>}
      <div className="db-series">
        {series.map((g, i) => {
          const blueTeam = g.ourSide === "blue" ? ourName : theirName;
          const redTeam = g.ourSide === "blue" ? theirName : ourName;
          return (
            <div className="db-game" key={i}>
              <div>
                <b>Game {i + 1}</b>
                <select aria-label={`Game ${i + 1} result`} value={g.result ?? ""}
                  onChange={(e) => onResult(i, (e.target.value || null) as GameDraft["result"])}>
                  <option value="">Result?</option><option value="won">We won</option><option value="lost">We lost</option>
                </select>
                {i === series.length - 1 && <button type="button" className="link" onClick={onRemoveLast}>Reopen</button>}
              </div>
              <SideStrip draft={g} side="blue" team={blueTeam} />
              <SideStrip draft={g} side="red" team={redTeam} />
            </div>
          );
        })}
      </div>
      {series.length > 0 && <p className="meta">Bans per game: {series.map((g, i) => `G${i + 1} ${bansOf(g).length}`).join(" · ")}</p>}
    </section>
  );
}
