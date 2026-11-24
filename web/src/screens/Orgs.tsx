// Orgs (D-103, D-143): one organization's record, form, roster, picks and bans, signature picks and
// every head-to-head for a patch, in the Stratejaiz layout. "Scout in Stratejaiz" makes it the
// opponent and opens the scouting flow.
import { useEffect, useRef, useState } from "react";
import { Portrait } from "../components/Icons";
import { MatchupDetail } from "../components/MatchupDetail";
import { Icon } from "../components/ui/Icon";
import { N } from "../components/ui/N";
import { RoleIcon, ROLE_NAME } from "../components/ui/RoleIcon";
import { TeamRecord } from "../components/ui/TeamRecord";
import { TeamPicker } from "../components/ui/TeamPicker";
import { clock, pct } from "../lib/format";
import { newestFirst } from "../lib/patches";
import { loadPrefs } from "../services/prefs";
import { ApiError, api, type Meta, type Org } from "../services/api";

interface OrgsProps {
  meta: Meta;
  team: string;
  locked: string[];
  onTeam: (teamId: string) => void;
  onScout: (teamId: string) => void;
}

const signed = (v: number | null | undefined) => (v == null ? "n/a" : `${v >= 0 ? "+" : "−"}${Math.abs(Math.round(v))}`);

/** Org dossier in the centred Stratejaiz layout. */
export function OrgsScreen({ meta, team, locked, onTeam, onScout }: OrgsProps) {
  const [patch, setPatch] = useState<string | null>(null);
  const [org, setOrg] = useState<Org | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [open, setOpen] = useState<string | null>(null);
  const scoped = useRef(false);
  const teams = [...meta.teams].sort((a, b) => String(a.name).localeCompare(String(b.name)));
  const nameOf = (id: string) => String(meta.teams.find((t) => String(t.team_id) === id)?.name ?? id);
  const [text, setText] = useState(nameOf(team));

  useEffect(() => { setPatch(null); setOpen(null); setText(nameOf(team)); }, [team]);

  useEffect(() => {
    const ctrl = new AbortController();
    api.org(team, patch, ctrl.signal)
      .then((o) => {
        setOrg(o); setError(null);
        // First patch filter (Settings, D-152): "latest" starts on the newest patch, once.
        if (!scoped.current) { scoped.current = true; if (loadPrefs().patchScope === "latest" && o.patches.length) setPatch(newestFirst(o.patches)[0]!); }
      })
      .catch((e) => { if (!ctrl.signal.aborted) setError(e instanceof ApiError ? e.message : String(e)); });
    return () => ctrl.abort();
  }, [team, patch]);

  const pickTeam = (value: string) => {
    setText(value);
    const t = meta.teams.find((x) => String(x.name) === value.trim());
    if (t) onTeam(String(t.team_id));
  };
  const rec = org?.record;
  const busiest = [...meta.teams].sort((a, b) => Number(b.games) - Number(a.games)).slice(0, 10);
  return (
    <div className="v2 og2">
      <section className="og2-head">
        <div className="og2-l">
          <span className="kicker">Library · organization</span>
          <h2 className="v2-h2">{nameOf(team)}<span className="v2-scope">{patch ? `Patch ${patch}` : "All patches"}</span></h2>
          <div className="og2-tools">
            <TeamPicker id="org-team" value={text} options={teams.map((t) => String(t.name))} placeholder="Type an org…" ariaLabel="Organization" onChange={pickTeam} />
            <select id="org-patch" aria-label="Patch" value={patch ?? ""} onChange={(e) => setPatch(e.target.value || null)}>
              <option value="">All patches</option>
              {org?.patches.map((p) => <option key={p} value={p}>Patch {p}</option>)}
            </select>
            <button type="button" className="mo-plan-btn" onClick={() => onScout(team)}>Scout in Stratejaiz →</button>
          </div>
          <div className="og2-chips" role="group" aria-label="Busiest orgs">
            {busiest.map((t) => (
              <button key={String(t.team_id)} type="button" className="rolechip" aria-pressed={String(t.team_id) === team} onClick={() => onTeam(String(t.team_id))}>{String(t.name)}</button>
            ))}
          </div>
        </div>
        {rec && (
          <div className="og2-rec">
            <span className="kicker">Record</span>
            <b className="num">{rec.wins}–{rec.losses}</b>
            <span>{pct(rec.win_rate)} won · {rec.games} games</span>
            <span className="meta">Blue {org.sides.blue?.wins ?? 0}–{(org.sides.blue?.games ?? 0) - (org.sides.blue?.wins ?? 0)} · Red {org.sides.red?.wins ?? 0}–{(org.sides.red?.games ?? 0) - (org.sides.red?.wins ?? 0)}</span>
          </div>
        )}
      </section>

      {error && <div className="error">{error}</div>}
      {!org && !error && <div className="panel skeleton">Loading…</div>}
      {org && rec && (
        <>
          <section className="v2-sec">
            <h3 className="v2-h3">Form</h3>
            <div className="og2-kpis">
              <span><b className="num">{signed(rec.avg_gd15)}</b><small>gold lead at 15:00 <N n={rec.gd15_n} /></small></span>
              <span><b className="num">{rec.avg_duration_s ? clock(rec.avg_duration_s) : "n/a"}</b><small>game length <N n={rec.games} /></small></span>
              <span><b className="num">{pct(rec.first_dragon_rate)}</b><small>first dragon taken <N n={rec.games} /></small></span>
              <span><b className="num">{pct(rec.first_baron_rate)}</b><small>first Baron taken <N n={rec.games} /></small></span>
              <span><b className="num">{rec.kills_per_game?.toFixed(1) ?? "n/a"} / {rec.deaths_per_game?.toFixed(1) ?? "n/a"}</b><small>kills / deaths per game <N n={rec.games} /></small></span>
              {org.identity
                ? <span><b className="num">{pct(org.identity.lead_conversion)} / {pct(org.identity.comeback_rate)}</b><small>win when +2k at 15 <N n={org.identity.lead_n} lowData={(org.identity.lead_n ?? 0) < 10} label="led" /> / comeback when −2k <N n={org.identity.behind_n} lowData={(org.identity.behind_n ?? 0) < 10} label="behind" /> · all patches</small></span>
                : <span><b className="num">–</b><small>leads and comebacks are all-patch only</small></span>}
            </div>
          </section>

          <div className="og2-two">
            <section className="v2-sec og2-card">
              <h3 className="v2-h3">Roster</h3>
              {org.roster.map((r) => (
                <div className="og2-player" key={r.role}><RoleIcon role={r.role} /><span className="meta">{ROLE_NAME[r.role] ?? r.role}</span><b>{r.player}</b><N n={r.games} label="games" /></div>
              ))}
            </section>
            <section className="v2-sec og2-card">
              <h3 className="v2-h3">Picks and bans</h3>
              <span className="kicker">Most picked · wins / games</span>
              <div className="og2-chipset">{org.picks.map((c) => (
                <span className="og2-champ" key={c.champion}><Portrait name={c.champion} side="them" size={28} />{c.champion}<small className="num">{c.wins ?? 0}/{c.n}</small></span>
              ))}</div>
              <span className="kicker">Most banned</span>
              <div className="og2-chipset">{org.bans.map((c) => (
                <span className="og2-champ" key={c.champion}><Portrait name={c.champion} side="none" size={28} />{c.champion}<small className="num">{c.n}×</small></span>
              ))}</div>
            </section>
          </div>

          <section className="v2-sec">
            <h3 className="v2-h3">Signature picks<span className="v2-scope">where they beat the champion's average</span></h3>
            <div className="og2-sigs">
              {org.signature_picks.map((s) => (
                <div className="og2-sig" key={s.champion}>
                  <Portrait name={s.champion} side="them" size={40} locked={locked.includes(s.champion)} />
                  <div style={{ minWidth: 0 }}>
                    <b>{s.champion}{locked.includes(s.champion) && <> <Icon name="lock" /><span className="lbl">locked</span></>}</b>
                    <TeamRecord wins={s.wins} picks={s.picks} shrunkWr={s.shrunk_wr} baseWr={s.base_wr} lowData={s.low_data} />
                  </div>
                </div>
              ))}
              {org.signature_picks.length === 0 && <span className="meta">No champion with 3+ games and an edge in this window.</span>}
            </div>
          </section>

          <section className="v2-sec">
            <h3 className="v2-h3">Head to head<span className="v2-scope">{org.head_to_head.length} opponents · click for the matchup</span></h3>
            <div className="og2-h2h" role="table" aria-label="Head to head">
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
            <p className="v2-note">Win share bar: this org's wins against each opponent. Aggregates only.</p>
          </section>
        </>
      )}
    </div>
  );
}
