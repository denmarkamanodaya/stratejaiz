import { laneFacts, laneHeadline, type LanePlan, roleTag } from "../../lib/plan";
import { ItemIcon, Portrait } from "../Icons";
import { N } from "../ui/N";

const STYLE_LABEL = { push: "Push", even: "Even", survive: "Survive" } as const;

/** What to tell each player: style chip, the lane facts with n, the core build and situational items. */
export function LaneRows({ lanes }: { lanes: LanePlan[] }) {
  return (
    <section className="panel">
      <div className="ph"><h2>Lane by lane</h2><span className="meta">Lane estimate from matchup games + both players' form (D-109) · options, not orders</span></div>
      <div className="gp-lanes">
        {lanes.map((l) => (
          <div className="gp-lane" key={l.role}>
            <span className="gp-role">{roleTag(l.role)}</span>
            <span className="gp-pair">
              <Portrait name={l.ours} size={34} /><span className="vs">vs</span><Portrait name={l.theirs} side="them" size={34} />
              <N n={l.basis_games} lowData={!l.counted} label="basis" />
            </span>
            <span className={`gp-style ${l.style}`}>{STYLE_LABEL[l.style]}</span>
            <span className="gp-instr">
              <b>{laneHeadline(l)}</b>
              {laneFacts(l).map((f) => <span key={f.text} className="meta">{f.text} <N n={f.n} lowData={f.lowData} /></span>)}
            </span>
            <span className="gp-build">
              {l.core ? (
                <>
                  <span className="gp-items">{l.core.items.map((it) => <ItemIcon key={it} name={it} />)}</span>
                  <span className="meta">Core: {l.core.items.join(" › ")} · won {Math.round(l.core.win_rate * 100)}% <N n={l.core.n} lowData={l.core.low_data} /></span>
                </>
              ) : <span className="meta">No core build with enough games.</span>}
              {l.situational.map((s) => <span key={s.item} className="gp-sit" title={s.why}>{s.item} · {s.why} <N n={s.n} /></span>)}
            </span>
          </div>
        ))}
      </div>
    </section>
  );
}
