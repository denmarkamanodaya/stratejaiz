import { useEffect, useState } from "react";
import { pct, ROLE_LABEL } from "../../lib/format";
import type { GameDraft } from "../../lib/draft";
import { assignRoles, picksOf } from "../../lib/draft";
import { ApiError, api, type DraftScore as Score } from "../../services/api";
import { Portrait } from "../Icons";
import { N } from "../ui/N";

interface DraftScoreProps {
  ourTeam: string;
  theirTeam: string;
  patch: string | null;
  draft: GameDraft;
  seriesPicks: string[][];
  byRole: Record<string, string[]>;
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
export function DraftScore({ ourTeam, theirTeam, patch, draft, seriesPicks, byRole }: DraftScoreProps) {
  const [score, setScore] = useState<Score | null>(null);
  const [error, setError] = useState<string | null>(null);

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
        <Meter label="Counter coverage" value={score.coverage.score} n={score.coverage.n}
          hint="Share of their picks we have an answer to (lane win 52%+ over 10+ games), from our player's pool when possible" />
      </div>
      <div className="ds-table" role="table" aria-label="Draft by role">
        <div className="ds-row head" role="row"><span>Role</span><span>Our pick · comfort</span><span>Their pick · lane</span><span>Best answer to them</span></div>
        {score.roles.map((r) => (
          <div className="ds-row" role="row" key={r.role}>
            <span className="rl">{ROLE_LABEL[r.role]}</span>
            <span className="ds-cell">
              {r.ours ? <><Portrait name={r.ours} /><b>{r.ours}</b><OffRole games={r.ours_role_games} role={r.role} />
                {r.comfort && <span className={`chip-level ${r.comfort.level}`} title={`${r.comfort.player ?? "Our player"}: ${r.comfort.wins}/${r.comfort.games} on ${r.ours}`}>
                  {LEVEL_LABEL[r.comfort.level]} · {r.comfort.games}g</span>}</> : <span className="meta">Not picked</span>}
            </span>
            <span className="ds-cell">
              {r.theirs ? <><Portrait name={r.theirs} side="them" /><b>{r.theirs}</b><OffRole games={r.theirs_role_games} role={r.role} />
                {r.lane && (r.lane.counted
                  ? <><span className={`num ${r.lane.p_win >= 0.5 ? "win" : "loss"}`}>{pct(r.lane.p_win)}</span><N n={r.lane.n} lowData={r.lane.low_data} /></>
                  : <span className="chip-level low" title={`Only ${r.lane.n} pro games of this pairing; not used in the estimate`}>no basis · n {r.lane.n}</span>)}</>
                : r.expected_enemy ? <span className="meta">Likely {r.expected_enemy}</span> : <span className="meta">Not picked</span>}
            </span>
            <span className="ds-cell">
              {r.answer ? <><Portrait name={r.answer.champion} /><b>{r.answer.champion}</b>
                <span className="num">{pct(r.answer.p_win)}</span>{r.answer.in_pool && <span className="chip-level high">in pool</span>}
                <N n={r.answer.n} lowData={r.answer.low_data} /></> : <span className="meta">{r.theirs || r.expected_enemy ? "No counter with 10+ games" : "—"}</span>}
            </span>
          </div>
        ))}
      </div>
    </section>
  );
}
