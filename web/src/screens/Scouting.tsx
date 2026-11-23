import { useEffect, useState } from "react";
import { ApiError, api, type Meta, type ScoutReport } from "../services/api";
import { pct, ROLE_LABEL } from "../lib/format";

/** Opponent dossier: roster, draft priority by phase, identity numbers, head-to-head, export. */
export function ScoutingScreen({ meta, team, onTeam }: { meta: Meta; team: string; onTeam: (t: string) => void }) {
  const [report, setReport] = useState<ScoutReport | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const ctrl = new AbortController();
    setReport(null);
    api.scout(team, ctrl.signal)
      .then((r) => { setReport(r); setError(null); })
      .catch((e) => { if (!ctrl.signal.aborted) setError(e instanceof ApiError ? e.message : String(e)); });
    return () => ctrl.abort();
  }, [team]);

  const identity = report?.identity[0] as Record<string, number | null> | undefined;
  return (
    <>
      <section className="panel row">
        <h2>Scouting</h2>
        <div style={{ display: "flex", gap: 8 }}>
          <select aria-label="Team" value={team} onChange={(e) => onTeam(e.target.value)}>
            {meta.teams.map((t) => <option key={String(t.team_id)} value={String(t.team_id)}>{String(t.name)}</option>)}
          </select>
          <a className="button" href={api.exportUrl("scout", "md", { team })} download="scout.md">Export .md</a>
          <a className="button" href={api.exportUrl("scout", "csv", { team })} download="scout.csv">Export .csv</a>
        </div>
      </section>
      {error && <div className="error">{error}</div>}
      {!report && !error && <div className="panel skeleton">Loading…</div>}
      {report && (
        <div className="grid2">
          <section className="panel">
            <h2>Roster (last 10 games)</h2>
            <table><tbody>{report.roster.map((r) => <tr key={r.role}><th>{ROLE_LABEL[r.role]}</th><td>{r.player_name}</td>
              <td className="meta">{r.games} games</td></tr>)}</tbody></table>
          </section>
          {identity && (
            <section className="panel">
              <h2>Identity</h2>
              <table><tbody>
                <tr><th>Games</th><td className="num">{identity.n}</td></tr>
                <tr><th>Gold diff @10 / @15 / @20</th><td className="num">{[identity.gd10, identity.gd15, identity.gd20].map((v) => v == null ? "n/a" : Math.round(v)).join(" / ")}</td></tr>
                <tr><th>Lead conversion (+2k @15)</th><td className="num">{pct(identity.lead_conversion)}</td></tr>
                <tr><th>Comeback rate (−2k @15)</th><td className="num">{pct(identity.comeback_rate)}</td></tr>
                <tr><th>Grub share / dragon share</th><td className="num">{pct(identity.grub_share)} / {pct(identity.dragon_share)}</td></tr>
                <tr><th>Blue / red WR</th><td className="num">{pct(identity.blue_wr)} / {pct(identity.red_wr)}</td></tr>
                <tr><th>Blind-pick share</th><td className="num">{pct(identity.blind_pick_share)}</td></tr>
              </tbody></table>
            </section>
          )}
          <section className="panel">
            <h2>Draft priority (rate per game)</h2>
            <table><tbody>{Object.entries(report.draft_priority).map(([phase, rows]) => (
              <tr key={phase}><th>{phase}</th><td>{rows.map((r) => `${r.champion} ${pct(r.rate)}`).join(", ") || "none"}</td></tr>
            ))}</tbody></table>
          </section>
          <section className="panel">
            <h2>Head-to-head</h2>
            <table><tbody>{report.head_to_head.map((h, i) => (
              <tr key={i}><th>{h.opponent ?? "?"}</th><td className="num">{h.wins}/{h.n} ({pct(h.wr)})</td></tr>
            ))}</tbody></table>
          </section>
        </div>
      )}
    </>
  );
}
