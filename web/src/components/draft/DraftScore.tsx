import { useEffect, useState } from "react";
import { pct, ROLE_LABEL } from "../../lib/format";
import type { GameDraft } from "../../lib/draft";
import { assignRoles, hasFreePick, pickReason, picksOf } from "../../lib/draft";
import { ApiError, api, type DraftScore as Score, type PickOption, type Playbook, type Role } from "../../services/api";
import { Portrait } from "../Icons";
import { InfoTip } from "../ui/InfoTip";
import { LaneTip } from "./LaneTip";
import { OurPickTip, TheirPickTip } from "./SuggestionTip";
import { N } from "../ui/N";
import { RolePicker, type Suggestion } from "./RolePicker";
import { RoleIcon } from "../ui/RoleIcon";
import { PickBuild, useBuilds } from "../match/BuildLab";

interface DraftScoreProps {
  ourTeam: string;
  theirTeam: string;
  patch: string | null;
  draft: GameDraft;
  seriesPicks: string[][];
  byRole: Record<string, string[]>;
  /** Pick options from the draft board for `pickRole` (null while loading). */
  pickSuggestions: PickOption[] | null;
  pickRole: Role;
  onPickRole: (role: Role) => void;
  theirUsual: Playbook["roles"] | null;
  theirName: string;
  champions: string[];
  locked: Set<string>;
  used: Set<string>;
  onSetRole: (who: "ours" | "theirs", role: Role, champion: string | null) => void;
  /** Fill a side from its likely lineup (usage score); returns a one-line result. */
  onLoadLineup: (who: "ours" | "theirs", replace: boolean) => Promise<string>;
  /** Open the Build Lab for a champion in a role, against the other side's pick when known (D-123). */
  onLab: (champion: string, role: Role, vs: string | null) => void;
}

const DEBOUNCE_MS = 150;
const LEVEL_LABEL: Record<string, string> = { high: "High", medium: "Medium", low: "Low" };

/** Flag a pick with fewer than 10 pro games in this role (all patches). */
function OffRole({ games, role }: { games: number | null | undefined; role: string }) {
  if (games == null || games >= 10) return null;
  return <span className="chip-level low" title={`Only ${games} pro games as ${ROLE_LABEL[role]}`}>off-role · {games}g</span>;
}

function Meter({ label, value, n, hint }: { label: string; value: number | null | undefined; n: number; hint: string }) {
  return (
    <div className="ds-meter" title={hint}>
      <span className="lbl">{label}</span>
      <span className="v num">{value == null ? "–" : pct(value)}</span>
      <span className="meter"><i style={{ width: `${(value ?? 0) * 100}%` }} /></span>
      <N n={n} lowData={n === 0} label={label === "Lanes" ? "lanes" : "picks"} />
    </div>
  );
}

/** Step 3: live score of our draft: win-chance estimate, lanes, comfort and counter coverage (D-104). */
export function DraftScore(props: DraftScoreProps) {
  const { ourTeam, theirTeam, patch, draft, seriesPicks, byRole } = props;
  const [score, setScore] = useState<Score | null>(null);
  const [open, setOpen] = useState<{ who: "ours" | "theirs"; role: Role } | null>(null);
  const [replace, setReplace] = useState(false);
  const [loadMsg, setLoadMsg] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const load = async (who: "ours" | "theirs") => {
    setBusy(true);
    try { setLoadMsg(await props.onLoadLineup(who, replace)); } finally { setBusy(false); }
  };
  const [error, setError] = useState<string | null>(null);
  const builds = useBuilds([...assignRoles(picksOf(draft, "ours"), byRole), ...assignRoles(picksOf(draft, "theirs"), byRole)]);

  useEffect(() => {
    const ctrl = new AbortController();
    const timer = window.setTimeout(() => {
      api.draftScore({ our_team: ourTeam, their_team: theirTeam, side: draft.ourSide, patch, series_picks: seriesPicks,
        ours: assignRoles(picksOf(draft, "ours"), byRole), theirs: assignRoles(picksOf(draft, "theirs"), byRole) }, ctrl.signal)
        .then((s) => { setScore(s); setError(null); })
        .catch((e) => { if (!ctrl.signal.aborted) setError(e instanceof ApiError ? e.message : String(e)); });
    }, DEBOUNCE_MS);
    return () => { window.clearTimeout(timer); ctrl.abort(); };
  }, [ourTeam, theirTeam, patch, draft, seriesPicks, byRole]);

  if (error) return <div className="error">{error}</div>;
  if (!score) return <div className="panel skeleton">Scoring the draft…</div>;

  const openPicker = (who: "ours" | "theirs", role: Role) => {
    if (who === "ours") props.onPickRole(role);
    setOpen(open && open.who === who && open.role === role ? null : { who, role });
  };
  const suggestions = (who: "ours" | "theirs", role: Role): Suggestion[] | null => {
    if (who === "ours") {
      if (props.pickRole !== role || props.pickSuggestions === null) return null;
      return props.pickSuggestions.map((o) => ({
        champion: o.champion, n: o.n, lowData: o.low_data, reason: pickReason(o), detail: <OurPickTip o={o} />,
        metric: o.p_win == null ? "–" : o.low_data ? "no basis" : pct(o.p_win),
      }));
    }
    if (!props.theirUsual) return null;
    const row = props.theirUsual.find((r) => r.role === role);
    return (row?.champions ?? []).map((c) => ({
      champion: c.champion, n: c.picks, lowData: c.low_data, metric: `${c.wins}/${c.picks}`,
      detail: <TheirPickTip c={c} role={role} team={props.theirName} />,
      reason: `${props.theirName}: ${c.wins} wins in ${c.picks} games on it` +
        (c.edge != null ? ` · ${c.edge >= 0 ? "+" : "−"}${Math.abs(Math.round(c.edge * 100))} pts vs the champion's average` : ""),
    }));
  };
  const cell = (who: "ours" | "theirs", role: Role, champ: string | null, children: React.ReactNode) => (
    <button type="button" className="ds-cell ds-edit" aria-haspopup="dialog" aria-expanded={open?.who === who && open.role === role}
      onClick={() => openPicker(who, role)} title={champ ? `Change ${who === "ours" ? "our" : "their"} ${ROLE_LABEL[role]}` : `Pick ${ROLE_LABEL[role]}`}>
      {children}<span className="ds-pen" aria-hidden="true">✎</span>
    </button>
  );
  const o = score.overall;
  return (
    <section className="panel">
      <div className="ph"><h2>Draft score</h2><span className="lbl">Updates with every pick · options, not guarantees</span></div>
      <div className="ds-top">
        <div className="ds-overall" title={o.basis}>
          <span className="lbl">Draft win chance (estimate)</span>
          <span className={`big num ${o.win_chance >= 0.5 ? "pct us" : "pct them"}`}>{pct(o.win_chance, 1)}</span>
          <span className="meta">Even start {pct(o.start_wp, 1)} · lane edge {o.lane_edge >= 0 ? "+" : "−"}{Math.abs(o.lane_edge * 100).toFixed(1)} pts
            from {o.n_lanes} of {o.n_lanes_shown} lanes</span>
          {o.n_lanes < o.n_lanes_shown && <span className="note-warn">{o.n_lanes_shown - o.n_lanes} lane{o.n_lanes_shown - o.n_lanes === 1 ? "" : "s"} not counted:
            fewer than 10 pro games of that pairing, so no basis yet.</span>}
        </div>
        <Meter label="Lanes" value={score.lanes.mean_p_win} n={score.lanes.n} hint="Mean lane win chance of the lanes where both sides have picked" />
        <Meter label="Comfort" value={score.comfort.score} n={score.comfort.n} hint="How much our players have played their picks: 20+ games each counts as full comfort" />
        <div className="ds-meter" title="Their picks where OUR pick is favoured in lane, with 10+ games of basis">
          <span className="lbl">Counter coverage</span>
          <span className="v num">{score.coverage.score == null ? "–" : pct(score.coverage.score)}</span>
          <span className="meter"><i style={{ width: `${(score.coverage.score ?? 0) * 100}%` }} /></span>
          <span className="meta">{score.coverage.covered ?? 0} of {score.coverage.n} of their picks answered by our pick</span>
        </div>
      </div>
      <div className="ds-load">
        <button type="button" className="iconbtn" disabled={busy} onClick={() => load("theirs")}
          title="Fill their roles with the champions they play best, by usage score (Settings)">Load their likely lineup</button>
        <button type="button" className="iconbtn" disabled={busy} onClick={() => load("ours")}
          title="Fill our roles with the champions we play best, by usage score (Settings)">Load our likely lineup</button>
        <label className="meta ds-mode"><input type="checkbox" checked={replace} onChange={(e) => setReplace(e.target.checked)} /> Replace picks already made</label>
        {loadMsg && <span className="meta">{loadMsg}</span>}
      </div>
      <div className="ds-table" role="table" aria-label="Draft by role">
        <div className="ds-row head" role="row"><span>Role</span><span>Our pick · comfort</span><span>Their pick · lane</span><span /><span>Best answer to them</span></div>
        {score.roles.map((r) => {
          const role = r.role as Role;
          return (
          <div className="ds-rowwrap" key={r.role}>
          <div className="ds-row" role="row">
            <span className="rl"><RoleIcon role={r.role} /></span>
            {cell("ours", role, r.ours, r.ours ? <span className="ds-pickcell"><span className="ds-pickline"><Portrait name={r.ours} /><b>{r.ours}</b><OffRole games={r.ours_role_games} role={r.role} />
                {r.comfort && <span className={`chip-level ${r.comfort.level}`} title={`${r.comfort.player ?? "Our player"}: ${r.comfort.wins}/${r.comfort.games} on ${r.ours}`}>
                  {LEVEL_LABEL[r.comfort.level]} · {r.comfort.games}g</span>}</span>
                <PickBuild build={builds.get(`${r.role}:${r.ours}`)} /></span> : <span className="meta">Pick {ROLE_LABEL[r.role]}…</span>)}
            {cell("theirs", role, r.theirs, r.theirs ? <span className="ds-pickcell"><span className="ds-pickline"><Portrait name={r.theirs} side="them" /><b>{r.theirs}</b><OffRole games={r.theirs_role_games} role={r.role} />
                {r.their_comfort && <span className="chip-level low" title={`${props.theirName}: ${r.their_comfort.wins}/${r.their_comfort.picks} on ${r.theirs}`}>
                  comfort pick · {r.their_comfort.wins}/{r.their_comfort.picks} · +{Math.round(r.their_comfort.edge * 100)} pts</span>}
                {r.lane && (r.lane.counted
                  ? <><span className={`num ${r.lane.p_win >= 0.5 ? "win" : "loss"}`}>{pct(r.lane.p_win)}</span>
                      <span className="src">{r.lane.source}</span><N n={r.lane.basis_games} lowData={false} label="basis" /></>
                  : <span className="chip-level low" title={`Only ${r.lane.basis_games} games of basis; not used in the estimate`}>no basis · {r.lane.basis_games}g</span>)}</span>
                <PickBuild build={builds.get(`${r.role}:${r.theirs}`)} /></span>
                : <span className="meta">{r.expected_enemy ? `Their ${ROLE_LABEL[r.role]}… (likely ${r.expected_enemy})` : `Their ${ROLE_LABEL[r.role]}…`}</span>)}
            {r.lane && r.ours && r.theirs ? <span className="ds-why"><InfoTip wide label={`How the ${ROLE_LABEL[r.role]} lane is estimated`}><LaneTip lane={r.lane} role={r.role} ours={r.ours} theirs={r.theirs} /></InfoTip>
              <button type="button" className="ds-lab" onClick={() => props.onLab(r.theirs!, role, r.ours)} title={`Their ${r.theirs} build, the counter build and synergy`}>lab</button></span>
              : r.theirs ? <span className="ds-why"><button type="button" className="ds-lab" onClick={() => props.onLab(r.theirs!, role, null)}>lab</button></span> : <span />}
            <span className="ds-cell">
              {r.answer ? <><Portrait name={r.answer.champion} /><b>{r.answer.champion}</b>
                <span className="num">{pct(r.answer.p_win)}</span>{r.answer.in_pool && <span className="chip-level high">in pool</span>}
                <N n={r.answer.n} lowData={r.answer.low_data} /></> : <span className="meta">{r.theirs || r.expected_enemy ? "No counter with 10+ games" : "—"}</span>}
            </span>
          </div>
          {open && open.role === role && (
            <RolePicker side={open.who} role={role} current={open.who === "ours" ? r.ours : r.theirs}
              suggestions={suggestions(open.who, role)} canAdd={hasFreePick(draft, open.who)}
              champions={props.champions} byRole={byRole} locked={props.locked} used={props.used}
              onPick={(c) => { props.onSetRole(open.who, role, c); setOpen(null); }} onClose={() => setOpen(null)} />
          )}
          </div>
          );
        })}
      </div>
    </section>
  );
}
