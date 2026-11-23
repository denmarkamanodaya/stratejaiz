import { useEffect, useState } from "react";
import { Portrait } from "../components/Icons";
import { N } from "../components/ui/N";
import { pct, ROLE_LABEL, ROLES } from "../lib/format";
import type { SetupState } from "../components/Setup";
import { assignRoles, picksOf } from "../lib/draft";
import { ApiError, api, type DraftScore, type Meta, type SettingsIO, type SettingsOut, type UsagePreview } from "../services/api";

type Usage = SettingsIO["usage"];
type Lane = NonNullable<SettingsIO["lane"]>;

const DEBOUNCE_MS = 200;
const FIELDS: { key: keyof Usage; label: string; min: number; max: number; step: number; help: string }[] = [
  { key: "weight_win_rate", label: "Win rate weight", min: 0, max: 1, step: 0.05,
    help: "Share of the score that comes from win rate. The rest comes from how often they play it." },
  { key: "prior_games", label: "Average games blended in (K)", min: 0, max: 50, step: 1,
    help: "Pulls small records toward the champion's normal win rate: a 5–0 streak counts as if K average games were added." },
  { key: "games_cap", label: "Games for full volume", min: 5, max: 100, step: 1,
    help: "How many games a team needs on a champion for the 'how often' part to count fully." },
  { key: "min_games", label: "Minimum games to count", min: 1, max: 20, step: 1,
    help: "Fewest games for a champion to appear as a usual pick or load into a lineup." },
];

const LANE_FIELDS: { key: keyof Lane; label: string; min: number; max: number; step: number; help: string }[] = [
  { key: "form_prior_games", label: "Form weight (games)", min: 0, max: 50, step: 1,
    help: "How many games' worth the players' form counts for when a matchup has few pro games. 0 = matchup games only." },
  { key: "cover_threshold", label: "Coverage threshold", min: 0.5, max: 0.7, step: 0.01,
    help: "Lane win chance at which our pick counts as answering theirs in Counter coverage." },
  { key: "min_player_games", label: "Player games for form", min: 1, max: 20, step: 1,
    help: "Fewest games a player needs on a champion to use their own record; below it the team's record is used." },
];

/** Worked example with the current values: 7 games, 5 wins on a champion that wins 50% overall. */
function example(u: Usage): string {
  const games = 7, wins = 5, base = 0.5;
  const shrunk = (wins + u.prior_games * base) / (games + u.prior_games);
  const volume = Math.min(games, u.games_cap) / u.games_cap;
  const score = 100 * (u.weight_win_rate * shrunk + (1 - u.weight_win_rate) * volume);
  return `7 games, 5 wins on a champion that wins 50% overall → win rate counted as ${pct(shrunk)} · volume ${pct(volume)} · usage score ${score.toFixed(1)}`;
}

/** Settings (D-108): the central usage score, with a live preview on one team before saving. */
export function SettingsScreen({ meta, team, setup }: { meta: Meta; team: string; setup: SetupState }) {
  const [info, setInfo] = useState<SettingsOut | null>(null);
  const [draft, setDraft] = useState<Usage | null>(null);
  const [lane, setLane] = useState<Lane | null>(null);
  const [laneScore, setLaneScore] = useState<DraftScore | null>(null);
  const [previewTeam, setPreviewTeam] = useState(team);
  const [preview, setPreview] = useState<UsagePreview | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const teams = [...meta.teams].sort((a, b) => String(a.name).localeCompare(String(b.name)));

  useEffect(() => {
    const ctrl = new AbortController();
    api.settings(ctrl.signal).then((s) => { setInfo(s); setDraft(s.current.usage); setLane(s.current.lane ?? null); })
      .catch((e) => { if (!ctrl.signal.aborted) setError(e instanceof ApiError ? e.message : String(e)); });
    return () => ctrl.abort();
  }, []);

  useEffect(() => {
    if (!draft) return;
    const ctrl = new AbortController();
    const timer = window.setTimeout(() => {
      api.previewSettings({ settings: { usage: draft }, team: previewTeam, patch: null }, ctrl.signal)
        .then(setPreview)
        .catch((e) => { if (!ctrl.signal.aborted) setError(e instanceof ApiError ? e.message : String(e)); });
    }, DEBOUNCE_MS);
    return () => { window.clearTimeout(timer); ctrl.abort(); };
  }, [draft, previewTeam]);

  // Lane preview: the current Draft board's picks scored with the values above (saved or not).
  useEffect(() => {
    if (!draft || !lane) return;
    const ours = assignRoles(picksOf(setup.draft, "ours"), meta.champions);
    const theirs = assignRoles(picksOf(setup.draft, "theirs"), meta.champions);
    const ctrl = new AbortController();
    const timer = window.setTimeout(() => {
      api.draftScore({ our_team: setup.ourTeam, their_team: setup.theirTeam, side: setup.draft.ourSide, ours, theirs,
        series_picks: setup.seriesPicks, patch: null, settings: { usage: draft, lane } }, ctrl.signal)
        .then(setLaneScore).catch(() => setLaneScore(null));
    }, DEBOUNCE_MS);
    return () => { window.clearTimeout(timer); ctrl.abort(); };
  }, [draft, lane, setup, meta.champions]);

  if (error && !info) return <div className="error">{error}</div>;
  if (!info || !draft || !lane) return <div className="panel skeleton">Loading settings…</div>;
  const dirty = JSON.stringify({ usage: draft, lane }) !== JSON.stringify({ usage: info.current.usage, lane: info.current.lane });
  const save = async () => {
    try { const s = await api.saveSettings({ usage: draft, lane }); setInfo(s); setMessage("Saved. Every screen now uses these values."); setError(null); }
    catch (e) { setError(e instanceof ApiError ? e.message : String(e)); }
  };
  const reset = async () => {
    try { const s = await api.resetSettings(); setInfo(s); setDraft(s.current.usage); setLane(s.current.lane ?? null); setMessage("Back to the defaults."); setError(null); }
    catch (e) { setError(e instanceof ApiError ? e.message : String(e)); }
  };

  return (
    <div className="stack">
      <section className="panel">
        <div className="ph"><h2>Usage score</h2><span className="lbl">How effective a team is with a champion</span></div>
        <p className="meta set-intro">One score from 0 to 100 that combines how often a team plays a champion and how well it does on it.
          It ranks "They usually pick" in the playbook and decides the quick-load lineups on the Draft screen.</p>
        <p className="set-formula">score = 100 × ( <b>{draft.weight_win_rate.toFixed(2)}</b> × win rate counted
          + <b>{(1 - draft.weight_win_rate).toFixed(2)}</b> × volume )
          <span className="meta"> · win rate counted = (wins + {draft.prior_games} × champion average) ÷ (games + {draft.prior_games})
          · volume = games ÷ {draft.games_cap}, at most 1</span></p>
        <p className="meta">{example(draft)}</p>
        {info.read_only && <p className="note-warn">Read-only on the hosted demo: these values stay at the defaults for every viewer.</p>}
        <div className="set-fields">
          {FIELDS.map((f) => {
            const value = draft[f.key];
            const fallback = info.defaults.usage[f.key];
            return (
              <div className="set-field" key={f.key}>
                <label htmlFor={`set-${f.key}`}><b>{f.label}</b> <span className="meta">default {fallback}</span></label>
                <div className="set-input">
                  <input type="range" id={`set-${f.key}`} min={f.min} max={f.max} step={f.step} value={value} disabled={info.read_only}
                    onChange={(e) => setDraft({ ...draft, [f.key]: Number(e.target.value) })} />
                  <input type="number" aria-label={`${f.label} value`} min={f.min} max={f.max} step={f.step} value={value} disabled={info.read_only}
                    onChange={(e) => setDraft({ ...draft, [f.key]: Math.min(f.max, Math.max(f.min, Number(e.target.value))) })} />
                </div>
                <span className="meta">{f.help}</span>
              </div>
            );
          })}
        </div>
        <div className="set-actions">
          <span className="meta">{dirty ? "Unsaved changes: the preview below already uses them." : message ?? "Saved values in use."}</span>
          <button type="button" className="iconbtn" disabled={!dirty} onClick={() => { setDraft(info.current.usage); setLane(info.current.lane ?? null); }}>Undo changes</button>
          <button type="button" className="iconbtn" disabled={info.read_only} onClick={reset}>Reset to defaults</button>
          <button type="button" className="iconbtn primary" disabled={!dirty || info.read_only} onClick={save}>Save</button>
        </div>
        {error && <div className="error">{error}</div>}
        <div className="caveat">The low-data flag (fewer than 10 games) is fixed by the project rules and not a setting.</div>
      </section>
      <section className="panel">
        <div className="ph"><h2>Lane estimate</h2><span className="lbl">Matchup games blended with player form</span></div>
        <p className="meta set-intro">When a matchup has few pro games, both players' form on their champions fills in: their record on it
          compared with their own average. lane = (matchup games × matchup % + form weight × form prior) ÷ (matchup games + form weight).
          A lane counts toward the Draft win chance once matchup games plus form games reach 10.</p>
        <div className="set-fields">
          {LANE_FIELDS.map((f) => (
            <div className="set-field" key={f.key}>
              <label htmlFor={`lane-${f.key}`}><b>{f.label}</b> <span className="meta">default {info.defaults.lane?.[f.key]}</span></label>
              <div className="set-input">
                <input type="range" id={`lane-${f.key}`} min={f.min} max={f.max} step={f.step} value={lane[f.key]} disabled={info.read_only}
                  onChange={(e) => setLane({ ...lane, [f.key]: Number(e.target.value) })} />
                <input type="number" aria-label={`${f.label} value`} min={f.min} max={f.max} step={f.step} value={lane[f.key]} disabled={info.read_only}
                  onChange={(e) => setLane({ ...lane, [f.key]: Math.min(f.max, Math.max(f.min, Number(e.target.value))) })} />
              </div>
              <span className="meta">{f.help}</span>
            </div>
          ))}
        </div>
        <span className="lbl">Preview on your current draft</span>
        {!laneScore && <p className="meta">Pick champions on the Draft screen to preview lanes here.</p>}
        {laneScore && (
          <div className="set-preview">
            <div className="set-prow head"><span>Role</span><span>Matchup</span><span>Matchup games</span><span>Basis</span><span>Lane estimate</span><span>Source</span><span>Counted</span></div>
            {laneScore.roles.filter((r) => r.lane).map((r) => (
              <div className="set-prow" key={r.role}>
                <span className="lbl">{ROLE_LABEL[r.role]}</span>
                <span>{r.ours} vs {r.theirs}</span>
                <span className="num">{r.lane!.n}</span>
                <span className="num">{r.lane!.basis_games}</span>
                <span className="num set-score">{pct(r.lane!.p_win, 1)}</span>
                <span className="meta">{r.lane!.source}</span>
                <span className="meta">{r.lane!.counted ? "yes" : "no basis"}</span>
              </div>
            ))}
            <p className="meta">Draft win chance {pct(laneScore.overall.win_chance, 1)} · coverage {laneScore.coverage.covered ?? 0} of {laneScore.coverage.n}</p>
          </div>
        )}
      </section>
      <section className="panel">
        <div className="ph">
          <h2>Live preview</h2>
          <select aria-label="Team to preview" value={previewTeam} onChange={(e) => setPreviewTeam(e.target.value)}>
            {teams.map((t) => <option key={String(t.team_id)} value={String(t.team_id)}>{String(t.name)}</option>)}
          </select>
        </div>
        {!preview && <span className="skeleton">Computing…</span>}
        {preview && (
          <div className="set-preview" role="table" aria-label="Usage scores per role">
            <div className="set-prow head" role="row"><span>Role</span><span>Champion</span><span>Games</span><span>Wins</span><span>Win rate counted</span><span>Volume</span><span>Score</span></div>
            {ROLES.map((role) => (preview.roles[role] ?? []).map((r, i) => (
              <div className="set-prow" role="row" key={`${role}-${r.champion}`}>
                <span className="lbl">{i === 0 ? ROLE_LABEL[role] : ""}</span>
                <span className="cell-champ">{r.champion && <Portrait name={r.champion} side="them" />}{r.champion}</span>
                <span className="num">{r.games}<N n={r.n} lowData={r.low_data} /></span>
                <span className="num">{r.wins}</span>
                <span className="num">{pct(r.shrunk_wr)} <span className="meta">avg {pct(r.base_wr)}</span></span>
                <span className="num">{pct(r.volume)}</span>
                <span className="num set-score">{r.score?.toFixed(1)}</span>
              </div>
            )))}
          </div>
        )}
        <div className="caveat">Top three per role for {preview?.team ?? "this team"}, all patches, using the values above (saved or not).</div>
      </section>
    </div>
  );
}
