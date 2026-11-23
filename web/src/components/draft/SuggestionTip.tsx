import { pct, ROLE_LABEL } from "../../lib/format";
import type { PickOption, Playbook } from "../../services/api";
import { Portrait } from "../Icons";

type Usual = Playbook["roles"][number]["champions"][number];

/** Designed card for one of OUR suggested picks: lane vs their laner, our player's record, why listed. */
export function OurPickTip({ o }: { o: PickOption }) {
  const lane = o.p_win != null && o.vs;
  return (
    <span className="lt">
      <span className="lt-head st-head">
        <Portrait name={o.champion} />
        <span><b className="st-name">{o.champion}</b><span className="lbl">Suggested for our {ROLE_LABEL[o.role]}</span></span>
      </span>
      <span className="lt-row">
        <span className="lbl">Lane against {o.vs ?? "their laner"}</span>
        {lane
          ? o.low_data
            ? <span>Only <b className="num">{o.n}</b> pro games of this matchup: <span className="chip-level low">no basis</span></span>
            : <span><b className={`num ${o.p_win! >= 0.5 ? "win" : "loss"}`}>{pct(o.p_win)}</b> lane win chance over <b className="num">{o.n}</b> pro games</span>
          : <span className="meta">Their laner isn't picked yet.</span>}
      </span>
      <span className="lt-row">
        <span className="lbl">Our player on it</span>
        {o.player_n
          ? <span><b className="num">{o.player_n}</b> pro games · <b className="num">{pct(o.player_wr ?? 0)}</b> win rate</span>
          : <span className="meta">Not in our player's pro pool</span>}
      </span>
      <span className="lt-foot">Listed because: {o.source === "our player's pool" ? "our player already plays it." : "it does well against their laner."}</span>
    </span>
  );
}

/** Designed card for one of THEIR usual picks: team record, edge over the champion's average, usage score. */
export function TheirPickTip({ c, role, team }: { c: Usual; role: string; team: string }) {
  return (
    <span className="lt">
      <span className="lt-head st-head">
        <Portrait name={c.champion} side="them" />
        <span><b className="st-name">{c.champion}</b><span className="lbl">{team} usually pick at {ROLE_LABEL[role]}</span></span>
      </span>
      <span className="lt-row">
        <span className="lbl">Team record</span>
        <span><b className="num">{c.wins}/{c.picks}</b> wins ({pct(c.picks ? c.wins / c.picks : 0)}){c.low_data && <> · <span className="chip-level low">few games</span></>}</span>
      </span>
      {c.edge != null && (
        <span className="lt-row">
          <span className="lbl">Compared with other teams</span>
          <span className={`lt-form ${c.edge > 0 ? "pos" : c.edge < 0 ? "neg" : ""}`}>{c.edge >= 0 ? "+" : "−"}{Math.abs(Math.round(c.edge * 100))} pts on this champion</span>
        </span>
      )}
      {c.usage_score != null && (
        <span className="lt-row">
          <span className="lbl">Usage score</span>
          <span><b className="num usage">{c.usage_score.toFixed(0)}</b> / 100 <span className="meta">(win rate and games, see Settings)</span></span>
        </span>
      )}
      <span className="lt-foot">Their record is pulled toward the champion's normal win rate, so short streaks don't dominate.</span>
    </span>
  );
}
