import type { MatchPrep } from "../../services/api";
import { pct, ROLE_LABEL } from "../../lib/format";
import { Portrait } from "../Icons";
import { N } from "../ui/N";

/** Five lane matchups: our portrait vs theirs, a tug bar at the lane win chance, GD15 and n. */
export function LaneTiles({ lanes }: { lanes: MatchPrep["lanes"] }) {
  return (
    <div className="lanes">
      {lanes.map((l) => (
        <div className="lane" key={l.role} title={`${l.ours} vs ${l.theirs}: ${l.source}`}>
          <div className="pair"><Portrait name={l.ours} /><span className="role">{ROLE_LABEL[l.role]}</span><Portrait name={l.theirs} side="them" /></div>
          <span className="tug"><i style={{ width: `${l.p_win * 100}%` }} /></span>
          <div className="foot">
            <span className={`pct ${l.p_win >= 0.5 ? "us" : "them"}`}>{pct(l.p_win)}</span>
            {l.gd15 != null && <span className="n" title="Gold difference at 15:00">GD15 {l.gd15 >= 0 ? "+" : "−"}{Math.abs(Math.round(l.gd15))}</span>}
            <N n={l.n} lowData={l.low_data} />
          </div>
        </div>
      ))}
    </div>
  );
}
