import { useState } from "react";
import type { Dragons, Fights } from "../../services/api";
import { clock, pct } from "../../lib/format";
import { BaronFightsPanel } from "../plan/BaronFightsPanel";
import { DragonsPanel } from "../plan/DragonsPanel";
import { N } from "../ui/N";
import { useMounted, useTip } from "./motion";

const LANE_NAME: Record<string, string> = { top: "Top", mid: "Mid", bot: "Bot", river: "River", other: "Jungle" };
const NEXT_NAME: Record<string, string> = { tower: "Tower", dragon: "Dragon", baron: "Baron", inhibitor: "Inhibitor", reset: "Reset" };
const num = (v: number | null | undefined, d = 1) => (v == null ? "n/a" : v.toFixed(d));
const gold = (v: number | null | undefined) => (v == null ? "n/a" : `${v >= 0 ? "+" : "−"}${(Math.abs(v) / 1000).toFixed(1)}k`);

function Kpi({ value, label, cls = "" }: { value: string; label: React.ReactNode; cls?: string }) {
  return <div className="st-kpi"><b className={`num ${cls}`}>{value}</b><span>{label}</span></div>;
}

function DragonsModule({ d }: { d: Dragons }) {
  const on = useMounted(d);
  const { show, hide, node } = useTip();
  const s = d.summary;
  const lg = d.league;
  return (
    <section className="st-mod">
      <h2 className="st-h2">Dragons</h2>
      <p className="st-muted">
        {d.fight_for.length ? <>They fight for <b>{d.fight_for.join(" and ")}</b></> : "No element they clearly fight for"}
        {d.give_up.length ? <>, and give up <b>{d.give_up.join(" and ")}</b>.</> : "."}
      </p>
      <div className="st-els">
        {d.elements.map((e, i) => (
          <div key={e.element} className="st-el" onMouseMove={(ev) => show(ev, <><b>{e.element}</b><br />they take {pct(e.share)} of its drakes · n {e.drakes}<br />win with this soul {pct(e.soul_wr)} · league {pct(e.league_soul_wr)} · {e.soul_games} soul games</>)} onMouseLeave={hide}>
            <span className="name">{e.element}</span>
            <span className="track"><i style={{ width: `${on ? (e.share ?? 0) * 100 : 0}%`, background: `var(--${e.element.toLowerCase()})`, opacity: e.share != null && !e.low_data && (e.share >= 0.6 || e.share <= 0.4) ? 1 : 0.5, transitionDelay: `${i * 60}ms` }} /><b /></span>
            <span className="num">{pct(e.share)} <N n={e.drakes} lowData={e.low_data} /></span>
          </div>
        ))}
        <span className="st-faint st-el-note">line = 50% (even)</span>
      </div>
      {s && (
        <div className="st-kpis">
          <Kpi value={pct(s.first_drake_share)} label={<>first drake · league 50% <N n={s.games} /></>} />
          <Kpi value={pct(s.soul_share)} label={<>reach soul{s.soul_s_p50 != null ? ` · ~${clock(s.soul_s_p50)}` : ""} · league {pct(lg?.soul_share)}</>} />
          <Kpi value={s.elder_games ? pct(s.elder_share) : "–"} label={<>Elder taken · league {pct(lg?.elder_share)} <N n={s.elder_games} /></>} />
        </div>
      )}
      {node}
    </section>
  );
}

function HeraldModule({ d }: { d: Dragons }) {
  const on = useMounted(d);
  const h = d.herald;
  const top = h.lanes.find((l) => l.drops > 0 && l.lane !== "other");
  const max = Math.max(0.01, ...h.lanes.map((l) => l.share ?? 0));
  return (
    <section className="st-mod">
      <h2 className="st-h2">Herald</h2>
      <p className="st-muted">{top ? <>They release Herald <b>{top.lane === "river" ? "in the river" : top.lane}</b> {pct(top.share)} of the time{top.t_p50 != null && <>, usually at <b>~{clock(top.t_p50)}</b></>}{top.delay_p50 != null && <>, {clock(top.delay_p50)} after taking it</>}. <N n={h.drops} /></> : "No Herald drops recorded for them."}</p>
      <div className="st-cols">
        {["top", "mid", "bot", "river", "other"].map((k, i) => {
          const l = h.lanes.find((x) => x.lane === k);
          return (
            <div key={k} className="st-colbar">
              <span className="num">{pct(l?.share)}</span>
              <i style={{ height: `${on ? ((l?.share ?? 0) / max) * 100 : 0}%`, opacity: l && top && l.lane === top.lane ? 1 : 0.45, transitionDelay: `${i * 70}ms` }} />
              <span>{LANE_NAME[k]}</span>
              <span className="st-faint">{l?.t_p50 != null ? `~${clock(l.t_p50)}` : ""}</span>
            </div>
          );
        })}
      </div>
      <p className="st-faint">After a drop a plate or tower in that lane falls: {h.lanes.filter((l) => l.conversion != null && l.drops > 0).map((l) => `${LANE_NAME[l.lane]} ${pct(l.conversion)} (n ${l.drops})`).join(" · ") || "no lane drops"}.</p>
    </section>
  );
}

function BaronModule({ f }: { f: Fights }) {
  const [view, setView] = useState<"took" | "gave">("took");
  const w = view === "took" ? f.took : f.gave;
  const lg = f.league;
  return (
    <section className="st-mod">
      <div className="st-row"><h2 className="st-h2">Baron</h2>
        <span className="st-pills" role="group" aria-label="Who has Baron">
          <button type="button" aria-pressed={view === "took"} onClick={() => setView("took")}>They take it</button>
          <button type="button" aria-pressed={view === "gave"} onClick={() => setView("gave")}>Their opponent takes it</button>
        </span>
      </div>
      {w ? (
        <>
          <p className="st-muted">{view === "took"
            ? <>With the buff they take <b>{num(w.towers)} towers</b> (league {num(lg?.towers)}) and <b>end the game {pct(w.ended_share)}</b> of the time.</>
            : <>When the other team has Baron they lose {num(w.towers)} towers (league {num(lg?.towers)}) and survive the buff {pct(w.ended_share != null ? 1 - w.ended_share : null)} of the time.</>} <N n={w.barons} lowData={w.low_data} /></p>
          <div className="st-kpis">
            <Kpi value={num(w.towers)} label={view === "took" ? "towers in 3 min" : "towers lost"} />
            <Kpi value={num(w.inhibitors)} label={view === "took" ? "inhibitors" : "inhibitors lost"} />
            <Kpi value={gold(w.swing)} label={<>gold swing <N n={w.swing_n} /></>} />
            <Kpi value={view === "took" ? num(w.kills) : num(w.kills_back)} label={view === "took" ? "kills while buffed" : "kills they get back"} />
          </div>
        </>
      ) : <p className="st-faint">No Baron in their games in this view.</p>}
      {f.first && <p className="st-faint">First Baron of the game: {pct(f.first.took_first_share)} <N n={f.first.games} lowData={f.first.low_data} />{f.first.first_s_p50 != null && <> · their first at ~{clock(f.first.first_s_p50)} (league ~{f.league_first?.first_s_p50 != null ? clock(f.league_first.first_s_p50) : "n/a"})</>}</p>}
    </section>
  );
}

function FightsModule({ f }: { f: Fights }) {
  const on = useMounted(f);
  const { show, hide, node } = useTip();
  const Xp = (i: number) => 90 + i * 230;
  const Yp = (p: number | null) => 120 - ((Math.min(0.75, Math.max(0.25, p ?? 0.5)) - 0.25) / 0.5) * 100;
  const pts = f.phases.map((p, i) => [Xp(i), Yp(p.win_share)] as const);
  return (
    <section className="st-mod">
      <h2 className="st-h2">Teamfights</h2>
      <p className="st-muted">Fights won (3+ kills within 15 s), against the league's 50%.</p>
      <svg className="st-line" viewBox="0 0 640 150" role="img" aria-label="Fights won by phase">
        <line x1={40} x2={620} y1={Yp(0.5)} y2={Yp(0.5)} stroke="var(--muted)" strokeDasharray="4 4" />
        <text x={624} y={Yp(0.5) + 4} className="st-tick">50%</text>
        <path d={pts.map(([x, y], i) => `${i ? "L" : "M"}${x} ${y}`).join(" ")} fill="none" stroke="var(--them)" strokeWidth={2.5} pathLength={100} className={`st-draw${on ? " on" : ""}`} />
        {f.phases.map((p, i) => (
          <g key={p.phase} className="st-mark" style={{ animationDelay: `${400 + i * 120}ms` }}
            onMouseMove={(e) => show(e, <><b>{{ laning: "Laning", mid: "Mid game", late: "Late" }[p.phase]}</b><br />won {p.wins} of {p.wins + p.losses} decided fights · {num(p.per_game, 2)} per game<br />time dead per death {p.dead_s ?? "n/a"} s · league {p.league_dead_s ?? "n/a"} s</>)} onMouseLeave={hide}>
            <circle cx={Xp(i)} cy={Yp(p.win_share)} r={7} fill="var(--them)" />
            <text x={Xp(i)} y={Yp(p.win_share) - 14} textAnchor="middle" className="st-point">{pct(p.win_share)}</text>
            <text x={Xp(i)} y={146} textAnchor="middle" className="st-dumb-label">{{ laning: "Laning", mid: "Mid", late: "Late" }[p.phase]}</text>
          </g>
        ))}
      </svg>
      <div className="st-follow">
        <span className="st-kicker">After a fight they win · 60 s</span>
        {f.after_win.next.map((x, i) => (
          <div key={x.next} className="st-fbar">
            <span>{NEXT_NAME[x.next]}</span>
            <span className="track"><i style={{ width: `${on ? (x.share ?? 0) * 100 : 0}%`, transitionDelay: `${i * 60}ms` }} /></span>
            <span className="num">{pct(x.share)} <span className="st-faint">lg {pct(f.league_after_win.next.find((y) => y.next === x.next)?.share)}</span></span>
          </div>
        ))}
        <p className="st-faint">After an ace: {f.after_ace.n ? f.after_ace.next.filter((x) => x.n).map((x) => `${NEXT_NAME[x.next]} ${pct(x.share)}`).join(" · ") : "none recorded"} <N n={f.after_ace.n} lowData={f.after_ace.low_data} /></p>
      </div>
      {node}
    </section>
  );
}

/** Dragon, Herald, Baron and teamfight modules (D-121); since D-122 the Opponent page's full evidence. */
export function ObjectivesPage({ dragons, fights, map }: { dragons: Dragons | null; fights: Fights | null; map?: React.ReactNode }) {
  return (
    <div className={`st-page${map ? " st-obj" : ""}`}>
      <div className="st-mods">
        {dragons && <DragonsModule d={dragons} />}
        {dragons && <HeraldModule d={dragons} />}
        {fights && <BaronModule f={fights} />}
        {fights && <FightsModule f={fights} />}
        {!dragons && !fights && <p className="st-faint">Loading…</p>}
        <details className="st-more"><summary>Full tables (soul win rates, Herald timing per lane, Baron both ways, death timers)</summary>
          {dragons && <DragonsPanel data={dragons} />}
          {fights && <BaronFightsPanel data={fights} />}
        </details>
      </div>
      {map && <div className="st-mapcol">{map}</div>}
    </div>
  );
}
