// Settings (D-108; redesigned D-152 from the approved settings-redesign mock): Appearance (per
// browser), Scoring (engine values every screen uses, with live formulas and previews), fixed Rules,
// and a Formula library to check every number. Centred Stratejaiz layout with a section menu.
import { useEffect, useState } from "react";
import { Portrait } from "../components/Icons";
import type { SetupState } from "../components/Setup";
import { Appearance } from "../components/settings/Appearance";
import { FormulaLibrary } from "../components/settings/FormulaLibrary";
import { RulesTable } from "../components/settings/RulesTable";
import { N } from "../components/ui/N";
import { assignRoles, picksOf } from "../lib/draft";
import { pct, ROLE_LABEL, ROLES } from "../lib/format";
import { laneEstimate, usageScore } from "../lib/formulas";
import { ApiError, api, type DraftScore, type Meta, type SettingsIO, type SettingsOut, type UsagePreview } from "../services/api";

type Full = Required<{ [K in keyof SettingsIO]: NonNullable<SettingsIO[K]> }>;
type Section = keyof Full;
interface FieldDef { section: Section; key: string; label: string; min: number; max: number; step: number; help: string; isNew?: boolean }

const DEBOUNCE_MS = 200;
const USAGE: FieldDef[] = [
  { section: "usage", key: "weight_win_rate", label: "Win rate weight", min: 0, max: 1, step: 0.05, help: "Share of the score from win rate; the rest is how often they play it." },
  { section: "usage", key: "prior_games", label: "Average games blended in (K)", min: 0, max: 50, step: 1, help: "Pulls small records toward the champion's normal win rate." },
  { section: "usage", key: "games_cap", label: "Games for full volume", min: 5, max: 100, step: 1, help: "Games at which the 'how often' part counts fully." },
  { section: "usage", key: "min_games", label: "Minimum games to count", min: 1, max: 20, step: 1, help: "Fewest games to appear as a usual pick or load into a lineup." },
];
const LANE: FieldDef[] = [
  { section: "lane", key: "form_prior_games", label: "Form weight (games)", min: 0, max: 50, step: 1, help: "Most games the players' form can count for. 0 = matchup games only." },
  { section: "lane", key: "cover_threshold", label: "Coverage threshold", min: 0.5, max: 0.7, step: 0.01, help: "Lane win chance at which our pick answers theirs." },
  { section: "lane", key: "min_player_games", label: "Player games for form", min: 1, max: 20, step: 1, help: "Fewest games on a champion to use the player's own record." },
  { section: "lane", key: "push_at", label: "Lane style: push at", min: 0.5, max: 0.6, step: 0.01, help: "Lane estimate at or above this: the plan says play forward.", isNew: true },
  { section: "lane", key: "survive_at", label: "Lane style: survive at", min: 0.4, max: 0.5, step: 0.01, help: "At or below this: the plan says play for even farm.", isNew: true },
];
const MORE: FieldDef[] = [
  { section: "draft", key: "min_shared_opponents", label: "Linked teams: shared opponents", min: 1, max: 6, step: 1, help: "Fewer than this and no head-to-head: the teams' records aren't compared.", isNew: true },
  { section: "insights", key: "fdr_q", label: "Insights false-discovery rate (q)", min: 0.05, max: 0.2, step: 0.01, help: "Lower = fewer cards marked 'clear'.", isNew: true },
  { section: "dragons", key: "fight_for", label: "Dragons: 'fight for' at", min: 0.55, max: 0.8, step: 0.01, help: "Share of an element's drakes that counts as a priority.", isNew: true },
  { section: "dragons", key: "give_up", label: "Dragons: 'give up' at", min: 0.2, max: 0.45, step: 0.01, help: "Share at or below which they give the element up.", isNew: true },
];
const NAV: [string, string][] = [["sg-appearance", "Appearance"], ["sg-scoring", "Scoring"], ["sg-rules", "Rules"], ["sg-formulas", "Formulas"]];

const read = (s: Full, f: FieldDef) => (s[f.section] as unknown as Record<string, number>)[f.key] ?? 0;
const write = (s: Full, f: FieldDef, v: number): Full => ({ ...s, [f.section]: { ...s[f.section], [f.key]: Math.min(f.max, Math.max(f.min, v)) } });

function Field({ f, value, fallback, disabled, onChange }: { f: FieldDef; value: number; fallback: number; disabled: boolean; onChange: (v: number) => void }) {
  const id = `set-${f.section}-${f.key}`;
  return (
    <div className="sg-field">
      <label htmlFor={id}><b>{f.label}{f.isNew && <span className="sg-new">new</span>}</b><span className="num">default {fallback}</span></label>
      <div className="sg-inp">
        <input type="range" id={id} min={f.min} max={f.max} step={f.step} value={value} disabled={disabled} onChange={(e) => onChange(Number(e.target.value))} />
        <input type="number" aria-label={`${f.label} value`} min={f.min} max={f.max} step={f.step} value={value} disabled={disabled} onChange={(e) => onChange(Number(e.target.value))} />
      </div>
      <span className="sg-help">{f.help}</span>
    </div>
  );
}

/** Settings screen: section menu on the left, cards on the right. */
export function SettingsScreen({ meta, team, setup }: { meta: Meta; team: string; setup: SetupState }) {
  const [info, setInfo] = useState<SettingsOut | null>(null);
  const [draft, setDraft] = useState<Full | null>(null);
  const [laneScore, setLaneScore] = useState<DraftScore | null>(null);
  const [previewTeam, setPreviewTeam] = useState(team);
  const [preview, setPreview] = useState<UsagePreview | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const teams = [...meta.teams].sort((a, b) => String(a.name).localeCompare(String(b.name)));

  useEffect(() => {
    const ctrl = new AbortController();
    api.settings(ctrl.signal).then((s) => { setInfo(s); setDraft(s.current as Full); })
      .catch((e) => { if (!ctrl.signal.aborted) setError(e instanceof ApiError ? e.message : String(e)); });
    return () => ctrl.abort();
  }, []);

  useEffect(() => {
    if (!draft) return;
    const ctrl = new AbortController();
    const timer = window.setTimeout(() => {
      api.previewSettings({ settings: { usage: draft.usage }, team: previewTeam, patch: null }, ctrl.signal)
        .then(setPreview).catch((e) => { if (!ctrl.signal.aborted) setError(e instanceof ApiError ? e.message : String(e)); });
    }, DEBOUNCE_MS);
    return () => { window.clearTimeout(timer); ctrl.abort(); };
  }, [draft?.usage, previewTeam]);

  // Lane preview: the current draft board's picks scored with the values above (saved or not).
  useEffect(() => {
    if (!draft) return;
    const ours = assignRoles(picksOf(setup.draft, "ours"), meta.champions);
    const theirs = assignRoles(picksOf(setup.draft, "theirs"), meta.champions);
    const ctrl = new AbortController();
    const timer = window.setTimeout(() => {
      api.draftScore({ our_team: setup.ourTeam, their_team: setup.theirTeam, side: setup.draft.ourSide, ours, theirs,
        series_picks: setup.seriesPicks, patch: null, settings: draft }, ctrl.signal)
        .then(setLaneScore).catch(() => setLaneScore(null));
    }, DEBOUNCE_MS);
    return () => { window.clearTimeout(timer); ctrl.abort(); };
  }, [draft, setup, meta.champions]);

  if (error && !info) return <div className="error">{error}</div>;
  if (!info || !draft) return <div className="panel skeleton">Loading settings…</div>;
  const defaults = info.defaults as Full;
  const dirty = JSON.stringify(draft) !== JSON.stringify(info.current);
  const ro = info.read_only;
  const save = async () => {
    try { const s = await api.saveSettings(draft); setInfo(s); setDraft(s.current as Full); setMessage("Saved. Every screen now uses these values."); setError(null); }
    catch (e) { setError(e instanceof ApiError ? e.message : String(e)); }
  };
  const reset = async () => {
    try { const s = await api.resetSettings(); setInfo(s); setDraft(s.current as Full); setMessage("Back to the defaults."); setError(null); }
    catch (e) { setError(e instanceof ApiError ? e.message : String(e)); }
  };
  const fields = (list: FieldDef[]) => list.map((f) => <Field key={`${f.section}.${f.key}`} f={f} value={read(draft, f)} fallback={read(defaults, f)} disabled={ro} onChange={(v) => setDraft(write(draft, f, v))} />);
  const u = draft.usage, ex = usageScore(7, 5, 0.5, u), ln = laneEstimate(4, 0.58, 0.54, 12, 8, draft.lane.form_prior_games);

  return (
    <div className="v2 sg">
      <div className="sg-top"><span className="kicker">Library</span><h2 className="v2-h2">Settings</h2></div>
      <div className="sg-layout">
        <nav className="sg-nav" aria-label="Settings sections">
          {NAV.map(([id, label]) => <a key={id} href={`#${id}`} onClick={(e) => { e.preventDefault(); document.getElementById(id)?.scrollIntoView({ block: "start" }); }}>{label}</a>)}
        </nav>
        <div className="sg-main">
          <section className="sg-sec" id="sg-appearance">
            <div className="sg-h"><span className="kicker">1 · Appearance</span><h3 className="v2-h3">How the app looks on this computer</h3><p className="sg-help">Saved in this browser only. Nothing here changes a number.</p></div>
            <Appearance />
          </section>

          <section className="sg-sec" id="sg-scoring">
            <div className="sg-h"><span className="kicker">2 · Scoring</span><h3 className="v2-h3">Values every screen uses</h3>
              <p className="sg-help">Saved for the whole app{ro ? "; read-only on the hosted demo, where they stay at the defaults" : ""}. Each group shows its formula with the current values and a worked example.</p></div>
            <div className="sg-card">
              <div className="sg-ch"><h3>Usage score</h3><span className="sg-help">ranks "They usually pick" and the quick-load lineups</span></div>
              <div className="sg-grid2">{fields(USAGE)}</div>
              <pre className="sg-f">{`score = 100 × ( ${u.weight_win_rate.toFixed(2)} × win rate counted + ${(1 - u.weight_win_rate).toFixed(2)} × volume )
win rate counted = (wins + ${u.prior_games} × champion average) ÷ (games + ${u.prior_games})
volume = min(games, ${u.games_cap}) ÷ ${u.games_cap}`}</pre>
              <p className="sg-help">Worked example: 7 games, 5 wins on a champion that wins 50% overall → win rate counted <b className="num">{pct(ex.shrunk, 1)}</b> · volume <b className="num">{pct(ex.volume)}</b> · usage score <b className="num">{ex.score.toFixed(1)}</b></p>
            </div>
            <div className="sg-card">
              <div className="sg-ch"><h3>Lane estimate</h3><span className="sg-help">matchup games blended with player form</span></div>
              <div className="sg-grid2">{fields(LANE)}</div>
              <pre className="sg-f">{`prior = 0.5 + side edge + (form_ours − form_theirs) ÷ 2      clamped 0.05 … 0.95
W     = min(form games ours, form games theirs, ${draft.lane.form_prior_games})
lane  = (matchup games × matchup % + W × prior) ÷ (matchup games + W)
counts when matchup games + W ≥ 10
thresholds use the side-neutral lane σ(logit lane − logit p_even): answers theirs ≥ ${draft.lane.cover_threshold.toFixed(2)} · push ≥ ${draft.lane.push_at.toFixed(2)} · survive ≤ ${draft.lane.survive_at.toFixed(2)}`}</pre>
              <p className="sg-help">Worked example: 4 matchup games at 58%, prior 54%, form games 12 and 8 → W <b className="num">{ln.w}</b> · lane <b className="num">{pct(ln.p, 1)}</b> · {ln.counted ? "counts" : "does not count yet"}</p>
              <span className="kicker">Preview on your current draft</span>
              {!laneScore && <p className="sg-help">Pick champions on the draft to preview lanes here.</p>}
              {laneScore && (
                <div className="set-preview">
                  <div className="set-prow head"><span>Role</span><span>Matchup</span><span>Matchup games</span><span>Basis</span><span>Lane estimate</span><span>Source</span><span>Counted</span></div>
                  {laneScore.roles.filter((r) => r.lane).map((r) => (
                    <div className="set-prow" key={r.role}>
                      <span className="lbl">{ROLE_LABEL[r.role]}</span><span>{r.ours} vs {r.theirs}</span><span className="num">{r.lane!.n}</span>
                      <span className="num">{r.lane!.basis_games}</span><span className="num set-score">{pct(r.lane!.p_win, 1)}</span>
                      <span className="meta">{r.lane!.source}</span><span className="meta">{r.lane!.counted ? "yes" : "no basis"}</span>
                    </div>
                  ))}
                  <p className="meta">Draft win chance {pct(laneScore.overall.win_chance, 1)} · coverage {laneScore.coverage.covered ?? 0} of {laneScore.coverage.n}</p>
                </div>
              )}
            </div>
            <div className="sg-card">
              <div className="sg-ch"><h3>Draft start, insights and dragons</h3><span className="sg-help">values that used to be fixed in code</span></div>
              <label className="sg-toggle"><input type="checkbox" checked={draft.draft.use_team_records} disabled={ro} onChange={(e) => setDraft({ ...draft, draft: { ...draft.draft, use_team_records: e.target.checked } })} />
                Use team records in the draft start <span className="sg-new">new</span></label>
              <span className="sg-help">Off: the start is the side only for every pair. On: team records count when the teams are linked.</span>
              <div className="sg-grid2">{fields(MORE)}</div>
            </div>
            <div className="sg-card">
              <div className="sg-ch"><h3>Usage score preview</h3>
                <select aria-label="Team to preview" value={previewTeam} onChange={(e) => setPreviewTeam(e.target.value)}>
                  {teams.map((t) => <option key={String(t.team_id)} value={String(t.team_id)}>{String(t.name)}</option>)}
                </select></div>
              {!preview && <span className="skeleton">Computing…</span>}
              {preview && (
                <div className="set-preview" role="table" aria-label="Usage scores per role">
                  <div className="set-prow head" role="row"><span>Role</span><span>Champion</span><span>Games</span><span>Wins</span><span>Win rate counted</span><span>Volume</span><span>Score</span></div>
                  {ROLES.map((role) => (preview.roles[role] ?? []).map((r, i) => (
                    <div className="set-prow" role="row" key={`${role}-${r.champion}`}>
                      <span className="lbl">{i === 0 ? ROLE_LABEL[role] : ""}</span>
                      <span className="cell-champ">{r.champion && <Portrait name={r.champion} side="them" />}{r.champion}</span>
                      <span className="num">{r.games}<N n={r.n} lowData={r.low_data} /></span><span className="num">{r.wins}</span>
                      <span className="num">{pct(r.shrunk_wr)} <span className="meta">avg {pct(r.base_wr)}</span></span>
                      <span className="num">{pct(r.volume)}</span><span className="num set-score">{r.score?.toFixed(1)}</span>
                    </div>
                  )))}
                </div>
              )}
              <span className="sg-help">Top three per role for {preview?.team ?? "this team"}, all patches, using the values above (saved or not).</span>
            </div>
            <div className="sg-savebar" role="region" aria-label="Save">
              <span className="sg-help">{dirty ? "Unsaved changes: the previews already use them." : message ?? "Saved values in use."}</span>
              {error && <span className="error">{error}</span>}
              <span className="sg-actions">
                <button type="button" className="iconbtn" disabled={!dirty} onClick={() => setDraft(info.current as Full)}>Undo changes</button>
                <button type="button" className="iconbtn" disabled={ro} onClick={reset}>Reset to defaults</button>
                <button type="button" className="iconbtn primary" disabled={!dirty || ro} onClick={save}>Save</button>
              </span>
            </div>
          </section>

          <section className="sg-sec" id="sg-rules">
            <div className="sg-h"><span className="kicker">3 · Rules</span><h3 className="v2-h3">Fixed on purpose</h3><p className="sg-help">These stay in code: they guard honesty or statistical validity, so a slider would let a screen overclaim.</p></div>
            <RulesTable />
          </section>

          <section className="sg-sec" id="sg-formulas">
            <div className="sg-h"><span className="kicker">4 · Formulas</span><h3 className="v2-h3">Check the computes</h3><p className="sg-help">Every number the app shows, as a formula with its current values and a small calculator. Type inputs from any screen to check its figure.</p></div>
            <FormulaLibrary settings={draft} />
          </section>
        </div>
      </div>
    </div>
  );
}
