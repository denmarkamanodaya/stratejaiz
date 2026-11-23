import { useEffect, useState } from "react";
import { Portrait } from "../components/Icons";
import { Icon } from "../components/ui/Icon";
import { N } from "../components/ui/N";
import { TeamRecord } from "../components/ui/TeamRecord";
import { pct, ROLE_LABEL } from "../lib/format";
import { ApiError, api, type Meta, type ScoutReport } from "../services/api";

type Identity = Record<string, number | null>;

const signed = (v: number | null | undefined) => (v == null ? "n/a" : `${v >= 0 ? "+" : "−"}${Math.abs(Math.round(v))}`);

/** Opponent dossier: identity tiles, draft priority, head-to-head and roster, each with n. */
export function ScoutingScreen({ meta, team, onTeam, locked }: { meta: Meta; team: string; onTeam: (t: string) => void; locked: string[] }) {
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

  const id = report?.identity[0] as Identity | undefined;
  const n = Number(id?.n ?? 0);
  const tiles: [string, string][] = id ? [
    [signed(id.gd15), "Gold lead at 15 min"], [pct(id.lead_conversion), "Win rate when +2k at 15"],
    [pct(id.comeback_rate), "Comeback rate when −2k at 15"], [pct(id.dragon_share), "Dragon share"],
    [pct(id.grub_share), "Void grubs share"], [`${pct(id.blue_wr)} / ${pct(id.red_wr)}`, "Blue / red side win rate"],
  ] : [];
  return (
    <div className="stack">
      <section className="panel">
        <div className="ph">
          <h2>Opponent identity</h2>
          <select aria-label="Team to scout" value={team} onChange={(e) => onTeam(e.target.value)}>
            {meta.teams.map((t) => <option key={String(t.team_id)} value={String(t.team_id)}>{String(t.name)}</option>)}
          </select>
        </div>
        {error && <div className="error">{error}</div>}
        {!report && !error && <div className="skeleton">Loading…</div>}
        {id && <div className="grid3">{tiles.map(([v, k]) => <div className="tile" key={k}><span className="v num">{v}</span><span className="k">{k}</span><N n={n} /></div>)}</div>}
        {report && (
          <div className="caveat">Roster (last 10 games): {report.roster.map((r) => `${ROLE_LABEL[r.role]} ${r.player_name} (${r.games})`).join(" · ")}
            {id?.blind_pick_share != null && ` · Blind-pick share ${pct(id.blind_pick_share)}`}</div>
        )}
      </section>
      {report && (
        <section className="panel">
          <div className="ph"><h2>Signature picks</h2><span className="lbl">Where they beat the champion's average</span></div>
          <div className="grid2">
            {report.signature_picks.map((s) => (
              <div className="sig" key={s.champion}>
                <Portrait name={s.champion} side="them" locked={locked.includes(s.champion)} />
                <div style={{ minWidth: 0 }}>
                  <b>{s.champion}{locked.includes(s.champion) && <><Icon name="lock" /><span className="lbl">locked</span></>}</b>
                  <TeamRecord wins={s.wins} picks={s.picks} shrunkWr={s.shrunk_wr} baseWr={s.base_wr} lowData={s.low_data} />
                  {s.bans_against > 0 && <span className="meta"> · opponents banned it {s.bans_against}×</span>}
                </div>
              </div>
            ))}
          </div>
          {report.signature_picks.length === 0 && <span className="meta">No champion with 3+ games and an edge for this team.</span>}
          <div className="caveat">Their record on each champion, pulled toward the champion's average over 10 games, so short streaks don't dominate.
            High edges make strong ban options; what pros did, not a must-ban.</div>
        </section>
      )}
      {report && (
        <div className="grid2">
          <section className="panel">
            <div className="ph"><h2>Draft priority</h2><span className="lbl">Rate per game, by phase</span></div>
            {Object.entries(report.draft_priority).map(([phase, rows]) => (
              <div className="pool" key={phase}>
                <span className="rl">{phase}</span>
                <div className="pp">
                  {rows.map((r) => <span className="c" key={r.champion}><Portrait name={r.champion} side="them" />{r.champion}<span className="n">{pct(r.rate)}</span><N n={r.n} /></span>)}
                  {rows.length === 0 && <span className="meta">none</span>}
                </div>
              </div>
            ))}
          </section>
          <section className="panel">
            <div className="ph"><h2>Head to head</h2><span className="lbl">Their wins / games</span></div>
            {report.head_to_head.map((h, i) => (
              <div className="h2h" key={i}>
                <span>vs {h.opponent ?? "unknown"}</span>
                <span className="tug"><i style={{ width: `${h.wr * 100}%` }} /></span>
                <span className="num" style={{ textAlign: "right" }}>{h.wins}/{h.n} <N n={h.n} /></span>
              </div>
            ))}
            {report.head_to_head.length === 0 && <span className="meta">No games against teams in the data.</span>}
            <div className="caveat">Bar shows the opponent's win share against each team.</div>
          </section>
        </div>
      )}
    </div>
  );
}
