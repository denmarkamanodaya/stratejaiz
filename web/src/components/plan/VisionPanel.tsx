import type { Vision } from "../../services/api";
import { clock, pct, ROLE_LABEL } from "../../lib/format";
import { N } from "../ui/N";

interface VisionPanelProps { vision: Vision; phase: string }

const PHASE_NAME: Record<string, string> = { laning: "Laning 0:00–14:00", mid: "Mid game 14:00–26:00", late: "Late 26:00+" };
const signed = (v: number, digits = 1) => `${v >= 0 ? "+" : "−"}${Math.abs(v).toFixed(digits)}`;

/** Their control-ward habits for the scrubber's phase (D-115, docs/design/vision-map-mock.html). */
export function VisionPanel({ vision, phase }: VisionPanelProps) {
  const p = vision.phases.find((x) => x.phase === phase) ?? vision.phases[0]!;
  const me = p.team;
  const lg = p.league;
  return (
    <div className="vis">
      <div className="ph"><h2>Their vision</h2><span className="meta">{PHASE_NAME[p.phase]} · control wards</span></div>
      {!me ? <span className="meta">No control wards recorded for {vision.team} in this phase.</span> : (
        <>
          <div className="vis-kpis">
            <div><span className="lbl">Control wards / game</span><b className="num">{me.per_game.toFixed(1)}</b>
              <span className="meta">league {lg?.per_game.toFixed(1) ?? "n/a"} <N n={me.games} /></span></div>
            <div><span className="lbl">First control ward</span><b className="num">{me.first_s_p50 != null ? clock(me.first_s_p50) : "n/a"}</b>
              <span className="meta">median · league {lg?.first_s_p50 != null ? clock(lg.first_s_p50) : "n/a"}</span></div>
            <div><span className="lbl">On our side of the map</span><b className="num">{pct(me.deep_share)}</b>
              <span className="meta">deep wards · league {pct(lg?.deep_share)}</span></div>
          </div>
          <span className="lbl">Their favourite spots</span>
          {p.spots.map((s, i) => {
            const d = (s.share - s.league_share) * 100;
            return (
              <div className="vis-spot" key={s.zone}>
                <span className="rk">{i + 1}</span>
                <span>{s.label} <span className="meta">· league {pct(s.league_share)} <b className={d >= 0 ? "pos" : "neg"}>{signed(d)} pts</b></span></span>
                <span className="num">{pct(s.share)} <N n={s.wards} lowData={s.low_data} /></span>
              </div>
            );
          })}
          <span className="lbl">Gaps: they rarely ward here</span>
          {p.gaps.length === 0
            ? <span className="meta">{p.low_data ? "Too few of their wards this phase to call a gap." : "No clear gap this phase: they ward where the league does."}</span>
            : p.gaps.map((g) => (
              <div className="vis-gap" key={g.zone}><span className="sw" /><span>{g.label}</span>
                <span className="num">{pct(g.share)} vs league {pct(g.league_share)} <N n={g.wards} lowData={g.low_data} /></span></div>
            ))}
          <span className="lbl">Who wards (whole game)</span>
          <div className="vis-roles">
            {vision.roles.map((r) => (
              <span key={r.role}><b>{ROLE_LABEL[r.role]}</b> <span className="num">{r.per_game.toFixed(1)}</span>
                <span className={r.per_game >= r.league_per_game ? "pos" : "neg"}> {signed(r.per_game - r.league_per_game)}</span> <N n={r.games} lowData={r.low_data} /></span>
            ))}
          </div>
          <span className="meta">Per game vs the league average for the role. A gap = the league puts 3%+ of its control wards there this phase and they put less than half that.</span>
        </>
      )}
    </div>
  );
}
