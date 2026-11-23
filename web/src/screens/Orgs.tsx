import { useEffect, useState } from "react";
import { Portrait } from "../components/Icons";
import { MatchupDetail } from "../components/MatchupDetail";
import { Icon } from "../components/ui/Icon";
import { N } from "../components/ui/N";
import { TeamRecord } from "../components/ui/TeamRecord";
import { clock, pct } from "../lib/format";
import { RoleIcon } from "../components/ui/RoleIcon";
import { ApiError, api, type Meta, type Org } from "../services/api";

interface OrgsProps {
  meta: Meta;
  team: string;
  locked: string[];
  isOpponent: boolean;
  onTeam: (teamId: string) => void;
  onSetOpponent: (teamId: string) => void;
}

const signed = (v: number | null | undefined) => (v == null ? "n/a" : `${v >= 0 ? "+" : "−"}${Math.abs(Math.round(v))}`);

/** Org dossier (D-103): record, form, roster, signature picks, picks/bans and every head-to-head, per patch. */
export function OrgsScreen({ meta, team, locked, isOpponent, onTeam, onSetOpponent }: OrgsProps) {
  const [patch, setPatch] = useState<string | null>(null);
  const [org, setOrg] = useState<Org | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [open, setOpen] = useState<string | null>(null);
  const teams = [...meta.teams].sort((a, b) => String(a.name).localeCompare(String(b.name)));

  useEffect(() => { setPatch(null); setOpen(null); }, [team]);

  useEffect(() => {
    const ctrl = new AbortController();
    api.org(team, patch, ctrl.signal)
      .then((o) => { setOrg(o); setError(null); })
      .catch((e) => { if (!ctrl.signal.aborted) setError(e instanceof ApiError ? e.message : String(e)); });
    return () => ctrl.abort();
  }, [team, patch]);

  const rec = org?.record;
  const busiest = [...meta.teams].sort((a, b) => Number(b.games) - Number(a.games)).slice(0, 10);
  return (
    <div className="stack">
      <div className="org-chips" role="group" aria-label="Quick team switch">
        {busiest.map((t) => (
          <button key={String(t.team_id)} type="button" className="rolechip" aria-pressed={String(t.team_id) === team} onClick={() => onTeam(String(t.team_id))}>{String(t.name)}</button>
        ))}
      </div>
      <section className="panel org-head">
        <div className="org-pick">
          <label className="lbl" htmlFor="org-team">Organization</label>
          <select id="org-team" className="org-select" value={team} onChange={(e) => onTeam(e.target.value)}>
            {teams.map((t) => <option key={String(t.team_id)} value={String(t.team_id)}>{String(t.name)}</option>)}
          </select>
          <label className="lbl" htmlFor="org-patch">Patch</label>
          <select id="org-patch" value={patch ?? ""} onChange={(e) => setPatch(e.target.value || null)}>
            <option value="">All patches</option>
            {org?.patches.map((p) => <option key={p} value={p}>Patch {p}</option>)}
          </select>
          <button type="button" className={`iconbtn${isOpponent ? "" : " primary"}`} disabled={isOpponent} onClick={() => onSetOpponent(team)}>
            {isOpponent ? "Current opponent" : "Set as opponent"}
          </button>
        </div>
        {rec && (
          <div className="org-record">
            <span className="big num">W {rec.wins} · L {rec.losses}</span>
            <span className="meta">{pct(rec.win_rate)} win rate · {rec.games} games{patch ? ` on patch ${patch}` : ""}</span>
            <span className="meta">Blue {org.sides.blue?.wins ?? 0}–{(org.sides.blue?.games ?? 0) - (org.sides.blue?.wins ?? 0)} ·
              Red {org.sides.red?.wins ?? 0}–{(org.sides.red?.games ?? 0) - (org.sides.red?.wins ?? 0)}</span>
          </div>
        )}
      </section>
      {error && <div className="error">{error}</div>}
      {!org && !error && <div className="panel skeleton">Loading…</div>}
      {org && rec && (
        <>
          <section className="panel">
            <div className="ph"><h2>Form</h2><span className="lbl">{patch ? `Patch ${patch}` : "All patches"}</span></div>
            <div className="grid3">
              <div className="tile"><span className="v num">{signed(rec.avg_gd15)}</span><span className="k">Average gold lead at 15 min</span><N n={rec.gd15_n} /></div>
              <div className="tile"><span className="v num">{rec.avg_duration_s ? clock(rec.avg_duration_s) : "n/a"}</span><span className="k">Average game length</span><N n={rec.games} /></div>
              <div className="tile"><span className="v num">{pct(rec.first_dragon_rate)}</span><span className="k">First dragon taken</span><N n={rec.games} /></div>
              <div className="tile"><span className="v num">{pct(rec.first_baron_rate)}</span><span className="k">First Baron taken</span><N n={rec.games} /></div>
              <div className="tile"><span className="v num">{rec.kills_per_game?.toFixed(1) ?? "n/a"} / {rec.deaths_per_game?.toFixed(1) ?? "n/a"}</span><span className="k">Kills / deaths per game</span><N n={rec.games} /></div>
              {org.identity
                ? <div className="tile"><span className="v num">{pct(org.identity.lead_conversion)} / {pct(org.identity.comeback_rate)}</span><span className="k">Win when +2k at 15 / comeback when −2k <span className="lbl">all patches</span></span><N n={org.identity.n} /></div>
                : <div className="tile"><span className="v num">–</span><span className="k">Lead conversion and comebacks are all-patch only</span></div>}
            </div>
          </section>
          <div className="grid2">
            <section className="panel">
              <div className="ph"><h2>Roster</h2><span className="lbl">Most games per role</span></div>
              {org.roster.map((r) => (
                <div className="pool" key={r.role}><span className="rl"><RoleIcon role={r.role} /></span><div className="pp"><b>{r.player}</b><N n={r.games} label="games" /></div></div>
              ))}
            </section>
            <section className="panel">
              <div className="ph"><h2>Picks and bans</h2><span className="lbl">Most often</span></div>
              <div className="pool"><span className="rl">Picks</span><div className="pp">{org.picks.map((c) => (
                <span className="c" key={c.champion}><Portrait name={c.champion} side="them" />{c.champion}<span className="n">{c.wins ?? 0}/{c.n}</span></span>
              ))}</div></div>
              <div className="pool"><span className="rl">Bans</span><div className="pp">{org.bans.map((c) => (
                <span className="c" key={c.champion}><Portrait name={c.champion} side="none" />{c.champion}<span className="n">{c.n}×</span></span>
              ))}</div></div>
            </section>
          </div>
          <section className="panel">
            <div className="ph"><h2>Signature picks</h2><span className="lbl">Where they beat the champion's average</span></div>
            <div className="grid2">
              {org.signature_picks.map((s) => (
                <div className="sig" key={s.champion}>
                  <Portrait name={s.champion} side="them" locked={locked.includes(s.champion)} />
                  <div style={{ minWidth: 0 }}>
                    <b>{s.champion}{locked.includes(s.champion) && <><Icon name="lock" /><span className="lbl">locked</span></>}</b>
                    <TeamRecord wins={s.wins} picks={s.picks} shrunkWr={s.shrunk_wr} baseWr={s.base_wr} lowData={s.low_data} />
                  </div>
                </div>
              ))}
            </div>
            {org.signature_picks.length === 0 && <span className="meta">No champion with 3+ games and an edge in this window.</span>}
          </section>
          <section className="panel">
            <div className="ph"><h2>Head to head</h2><span className="lbl">{org.head_to_head.length} opponents · click a row for the matchup</span></div>
            <div className="h2h-table" role="table" aria-label="Head to head">
              <div className="h2h-row head" role="row">
                <span>Opponent</span><span>Win share</span><span>W–L</span><span>Blue / red</span><span>Length</span><span>GD@15</span><span>Games</span>
              </div>
              {org.head_to_head.map((h) => (
                <div key={h.opp_id}>
                  <button type="button" className={`h2h-row${open === h.opp_id ? " open" : ""}`} role="row" aria-expanded={open === h.opp_id}
                    onClick={() => setOpen(open === h.opp_id ? null : h.opp_id)}>
                    <b>vs {h.opp}</b>
                    <span className="tug"><i style={{ width: `${(h.win_rate ?? 0) * 100}%` }} /></span>
                    <span className="num">{h.wins}–{h.losses} <span className="meta">{pct(h.win_rate)}</span></span>
                    <span className="num meta">{h.blue.wins}/{h.blue.games} · {h.red.wins}/{h.red.games}</span>
                    <span className="num meta">{h.avg_duration_s ? clock(h.avg_duration_s) : "n/a"}</span>
                    <span className="num meta">{signed(h.avg_gd15)}</span>
                    <span><N n={h.games} lowData={h.low_data} /></span>
                  </button>
                  {open === h.opp_id && <MatchupDetail teamId={team} oppId={h.opp_id} patch={patch} />}
                </div>
              ))}
            </div>
            <div className="caveat">Win share bar: this org's wins against each opponent. Aggregates only (no per-game list in the hosted demo).</div>
          </section>
        </>
      )}
    </div>
  );
}
