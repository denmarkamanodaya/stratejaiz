import { useEffect, useState } from "react";
import type { SetupState } from "../components/Setup";
import { ApiError, api, type DraftBoard, type Meta } from "../services/api";
import { pct, ROLE_LABEL } from "../lib/format";

/** Fearless draft board: earlier games' picks lock champions; their remaining comfort picks; bans. */
export function DraftBoardScreen({ meta, setup, onSetup, onOpenPrep }: {
  meta: Meta; setup: SetupState; onSetup: (s: SetupState) => void; onOpenPrep: () => void;
}) {
  const [board, setBoard] = useState<DraftBoard | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [draftText, setDraftText] = useState(setup.seriesPicks.map((g) => g.join(", ")).join("\n"));
  const allChamps = [...new Set(Object.values(meta.champions).flat())].sort();
  const known = new Set(allChamps);

  useEffect(() => {
    const ctrl = new AbortController();
    api.draftBoard({ our_team: setup.ourTeam, their_team: setup.theirTeam, series_picks: setup.seriesPicks,
      game_number: setup.gameNumber }, ctrl.signal)
      .then((b) => { setBoard(b); setError(null); })
      .catch((e) => { if (!ctrl.signal.aborted) setError(e instanceof ApiError ? e.message : String(e)); });
    return () => ctrl.abort();
  }, [setup.ourTeam, setup.theirTeam, setup.seriesPicks, setup.gameNumber]);

  const applySeries = () => {
    const games = draftText.split("\n").map((l) => l.split(",").map((c) => c.trim()).filter(Boolean)).filter((g) => g.length);
    const unknown = games.flat().filter((c) => !known.has(c));
    if (unknown.length) { setError(`Unknown champion(s): ${unknown.join(", ")}`); return; }
    onSetup({ ...setup, seriesPicks: games, gameNumber: Math.min(5, games.length + 1) });
  };

  return (
    <>
      <section className="panel">
        <h2>Series so far (Fearless)</h2>
        <p className="meta">One line per earlier game: every champion picked by either team, comma-separated.
          Everything listed is locked for the rest of the series.</p>
        <textarea aria-label="Picks in earlier games" rows={4} style={{ width: "100%", font: "inherit", fontSize: 12 }}
          value={draftText} onChange={(e) => setDraftText(e.target.value)} placeholder="Azir, Vi, Kalista, Rumble, Rell, …" />
        <div className="row">
          <span className="meta">Next game: {setup.gameNumber} · {setup.seriesPicks.flat().length} champions locked</span>
          <div style={{ display: "flex", gap: 8 }}>
            <button className="primary" type="button" onClick={applySeries}>Apply locks</button>
            <button className="primary" type="button" onClick={onOpenPrep}>Send to Match Prep</button>
          </div>
        </div>
        {error && <div className="error">{error}</div>}
      </section>
      {board && (
        <div className="grid2">
          <section className="panel">
            <h2>Ban options (their best unlocked picks)</h2>
            <ol>{board.ban_suggestions.map((b) => <li key={b.champion}>{b.champion} <span className="meta">score {b.score}</span></li>)}</ol>
            <p className="meta">{board.note}</p>
          </section>
          <section className="panel">
            <h2>Their remaining comfort picks</h2>
            <table><tbody>
              {Object.entries(board.their_pools).map(([role, pool]) => (
                <tr key={role}><th>{ROLE_LABEL[role]} {pool.player}</th>
                  <td><div className="chips">{pool.comfort.map((c) => <span key={c.champion} className="chip ok">
                    {c.champion} {pct(c.wr)} (n {c.n}){c.low_data ? " · low data" : ""}</span>)}</div></td></tr>
              ))}
            </tbody></table>
          </section>
          <section className="panel">
            <h2>Our players' unlocked pools</h2>
            <table><tbody>
              {Object.entries(board.our_pools).map(([role, pool]) => (
                <tr key={role}><th>{ROLE_LABEL[role]}</th>
                  <td>{pool.map((c) => `${c.champion} (n ${c.n})`).join(", ") || "none"}</td></tr>
              ))}
            </tbody></table>
            <p className="meta">Locked: {board.locked.map((c) => <span key={c} className="locked">{c} </span>)}</p>
          </section>
        </div>
      )}
    </>
  );
}
