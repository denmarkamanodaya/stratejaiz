import { ChampImg } from "../Icons";
import { type GameDraft, ownerOf, ORDER, picksOf, type Side } from "../../lib/draft";

interface SeriesGridProps {
  series: GameDraft[];
  bestOf: number;
  gameNumber: number;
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
      <span className="db-lbl">{team} · {side}</span>
      <div className="db-strip">
        {picksOf(draft, who).map((p) => (
          <span className={`lk${side === "red" ? " t" : ""}`} key={p.champion} title={`${p.champion} (locked for the rest of the series)`}><ChampImg name={p.champion} /></span>
        ))}
        <span className="db-sep" />
        {bans.map((c) => <span className="lk banned" key={c} title={`${c} (banned, not locked)`}><ChampImg name={c} /></span>)}
      </div>
    </div>
  );
}

/** Fearless series: each finished game's locked picks (struck through) and bans; open games as dashed slots. */
export function SeriesGrid({ series, bestOf, gameNumber, ourName, theirName, onResult, onRemoveLast }: SeriesGridProps) {
  const open = Array.from({ length: Math.max(0, bestOf - series.length - 1) }, (_, k) => gameNumber + 1 + k);
  return (
    <section className="panel">
      <div className="ph"><h2>Fearless series</h2><span className="lbl">Picked champions stay locked for the rest of the series</span></div>
      <div className="db-series">
        {series.map((g, i) => (
          <div className="db-game" key={i}>
            <div>
              <span className="g">Game {i + 1}</span>
              <select aria-label={`Game ${i + 1} result`} value={g.result ?? ""}
                onChange={(e) => onResult(i, (e.target.value || null) as GameDraft["result"])}>
                <option value="">Result?</option><option value="won">We won</option><option value="lost">We lost</option>
              </select>
              {i === series.length - 1 && <button type="button" className="link" onClick={onRemoveLast}>Reopen</button>}
            </div>
            <SideStrip draft={g} side="blue" team={g.ourSide === "blue" ? ourName : theirName} />
            <SideStrip draft={g} side="red" team={g.ourSide === "blue" ? theirName : ourName} />
          </div>
        ))}
        {series.length < bestOf && (
          <div className="db-game"><div><span className="g">Game {gameNumber}</span><span className="lbl">Drafting now</span></div>
            <span className="meta">Being drafted below</span><span /></div>
        )}
        {open.map((g) => (
          <div className="db-game open" key={g}><div><span className="g">Game {g}</span><span className="lbl">Open</span></div>
            <div className="db-strip">{Array.from({ length: 5 }, (_, k) => <span className="lk open" key={k} />)}</div>
            <div className="db-strip">{Array.from({ length: 5 }, (_, k) => <span className="lk open" key={k} />)}</div></div>
        ))}
      </div>
    </section>
  );
}
