import type { Dragons } from "../../services/api";
import { clock, pct } from "../../lib/format";
import { N } from "../ui/N";

const LANE_NAME: Record<string, string> = { mid: "Mid", bot: "Bot", top: "Top", river: "River", other: "Jungle" };
const LANE_COLOUR: Record<string, string> = { mid: "var(--gold)", bot: "var(--us)", top: "var(--them)", river: "var(--muted)", other: "var(--line)" };
const pts = (v: number) => `${v >= 0 ? "+" : "−"}${Math.abs(Math.round(v * 100))} pts`;

/** Dragon soul by element and Herald drops for their team (D-116, docs/design/dragons-herald-mock.html). */
export function DragonsPanel({ data }: { data: Dragons }) {
  const s = data.summary;
  const lg = data.league;
  const h = data.herald;
  const top = h.lanes.find((l) => l.drops > 0 && l.lane !== "other");
  const habit = [data.fight_for.length ? `They fight for ${data.fight_for.join(" and ")}` : "", data.give_up.length ? `give up ${data.give_up.join(" and ")}` : ""]
    .filter(Boolean).join(", and ");
  return (
    <section className="panel">
      <div className="ph"><h2>Dragons and Herald</h2><span className="meta">{data.team}'s habits vs the league · options, not orders</span></div>
      <div className="dh-cols">
        <div className="dh-box">
          <span className="lbl">Dragon soul by element</span>
          <span className="gp-goal">{habit ? `${habit}.` : "No element they clearly fight for or give up (60% / 40% of its drakes)."}</span>
          <div className="dh-table" role="table" aria-label="Dragon elements">
            <div className="dh-row head" role="row"><span>Element</span><span>Drakes they take</span><span /><span>Win % with this soul</span><span>Soul games</span></div>
            {data.elements.map((e) => {
              const strong = e.share != null && !e.low_data && (e.share >= 0.6 || e.share <= 0.4);
              return (
                <div className={`dh-row${strong ? " sel" : ""}`} role="row" key={e.element}>
                  <span className="dh-el"><i style={{ background: `var(--${e.element.toLowerCase()})` }} />{e.element}</span>
                  <span className="num">{pct(e.share)} {e.share != null && <b className={e.share >= 0.5 ? "pos" : "neg"}>{pts(e.share - 0.5)}</b>} <N n={e.drakes} lowData={e.low_data} /></span>
                  <span className="dh-bar"><i style={{ width: `${(e.share ?? 0) * 100}%` }} /><b /></span>
                  <span className="num">{e.soul_games ? pct(e.soul_wr) : "–"} <span className="meta">league {pct(e.league_soul_wr)}</span></span>
                  <span><N n={e.soul_games} /></span>
                </div>
              );
            })}
          </div>
          {s && (
            <div className="dh-facts">
              <div><span className="lbl">First drake</span><b className="num">{pct(s.first_drake_share)}</b><span className="meta">they take it · league 50% <N n={s.games} /></span></div>
              <div><span className="lbl">Soul reached</span><b className="num">{pct(s.soul_share)}</b>
                <span className="meta">of their games{s.soul_s_p50 != null ? ` · median ${clock(s.soul_s_p50)}` : ""} · league {pct(lg?.soul_share)}</span></div>
              <div><span className="lbl">Elder taken</span><b className="num">{s.elder_games ? pct(s.elder_share) : "–"}</b>
                <span className="meta">when Elder was taken · league {pct(lg?.elder_share)} <N n={s.elder_games} /></span></div>
            </div>
          )}
          <span className="meta">Drakes they take = their share of each element's drakes in their games (50% = even; the line marks it). The soul takes the third drake's element and goes to the first team with four drakes.</span>
        </div>
        <div className="dh-box">
          <span className="lbl">Herald drops</span>
          <span className="gp-goal">{top ? `They release Herald ${LANE_NAME[top.lane]?.toLowerCase()} ${pct(top.share)} of the time${top.t_p50 != null ? `, usually at ~${clock(top.t_p50)}` : ""}${top.delay_p50 != null ? `, ${clock(top.delay_p50)} after taking it` : ""}.` : "No Herald drops recorded for them."}</span>
          {h.lanes.filter((l) => l.drops > 0).map((l) => (
            <div className="dh-lane" key={l.lane}>
              <span style={{ color: LANE_COLOUR[l.lane], fontWeight: 600 }}>{LANE_NAME[l.lane]}</span>
              <span className="dh-lb"><i style={{ width: `${(l.share ?? 0) * 100}%`, background: LANE_COLOUR[l.lane] }} /></span>
              <span className="num">{pct(l.share)}{l.t_p50 != null ? ` · ~${clock(l.t_p50)}` : ""} <span className="meta">league {pct(l.league_share)}</span></span>
              <N n={l.drops} lowData={l.low_data} />
            </div>
          ))}
          <span className="lbl" style={{ marginTop: 6 }}>What follows a drop (90 s)</span>
          {h.lanes.filter((l) => l.conversion != null && l.drops > 0).map((l) => (
            <div className="dh-lane" key={`c-${l.lane}`}>
              <span>{LANE_NAME[l.lane]}</span>
              <span className="meta" style={{ gridColumn: "span 2" }}>a plate or tower in that lane falls {pct(l.conversion)} of the time</span>
              <N n={l.drops} lowData={l.low_data} />
            </div>
          ))}
          <span className="meta">Turn on "Herald drops" on the map to see where. River and jungle drops walk to the nearest lane, so no lane conversion is shown for them.</span>
        </div>
      </div>
    </section>
  );
}
