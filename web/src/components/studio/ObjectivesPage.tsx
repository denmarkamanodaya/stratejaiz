// Objectives & fights as a story (D-121; redesigned D-151 from the approved objectives-redesign mock):
// their three biggest gaps from the league, one clock of their objective timings against the league,
// then numbered chapters in game-time order (Dragons, Herald, Baron, Teamfights), each with a headline,
// the current visual, our options and n. Engine numbers only; options, not orders.
import { useState } from "react";
import type { Dragons, Fights, GamePlan } from "../../services/api";
import { clock, pct } from "../../lib/format";
import { BaronFightsPanel } from "../plan/BaronFightsPanel";
import { DragonsPanel } from "../plan/DragonsPanel";
import { N } from "../ui/N";
import { diamond } from "../../lib/shapes";
import { useMounted, useTip } from "./motion";

const LANE_NAME: Record<string, string> = { top: "Top", mid: "Mid", bot: "Bot", river: "River", other: "Jungle" };
const PHASE_NAME: Record<string, string> = { laning: "Laning", mid: "Mid game", late: "Late" };
const MIN_N = 10; // takeaways and headlines use only stats with 10+ games (rule 4: low data is flagged, not ranked)
const num = (v: number | null | undefined, d = 1) => (v == null ? "n/a" : v.toFixed(d));
const gold = (v: number | null | undefined) => (v == null ? "n/a" : `${v >= 0 ? "+" : "−"}${(Math.abs(v) / 1000).toFixed(1)}k`);
const pts = (v: number) => `${v >= 0 ? "+" : "−"}${Math.abs(Math.round(v * 100))} pts`;

function Kpi({ value, label, cls = "" }: { value: string; label: React.ReactNode; cls?: string }) {
  return <div className="st-kpi"><b className={`num ${cls}`}>{value}</b><span>{label}</span></div>;
}

interface Gap { chapter: number; title: string; value: string; vs: string; gap: number; n: number }

/** Every share-type stat against its baseline, in percentage points, so they rank on one scale. */
function gapsOf(d: Dragons | null, f: Fights | null): Gap[] {
  const out: Gap[] = [];
  if (d) {
    for (const e of d.elements) {
      if (e.share == null || e.low_data || e.drakes < MIN_N) continue;
      out.push({ chapter: 1, title: e.share >= 0.5 ? `More than their share of ${e.element} drakes` : `Less than their share of ${e.element} drakes`, value: pct(e.share), vs: `of ${e.element} drakes taken · even is 50%`, gap: e.share - 0.5, n: e.drakes });
    }
    const s = d.summary, lg = d.league;
    if (s && s.games >= MIN_N && s.first_drake_share != null) out.push({ chapter: 1, title: s.first_drake_share >= 0.5 ? "They take first drake" : "They concede first drake", value: pct(s.first_drake_share), vs: "first drakes · even is 50%", gap: s.first_drake_share - 0.5, n: s.games });
    if (s && lg && s.games >= MIN_N && s.soul_share != null && lg.soul_share != null) out.push({ chapter: 1, title: s.soul_share >= lg.soul_share ? "They reach dragon soul often" : "They rarely reach dragon soul", value: pct(s.soul_share), vs: `of games reach soul · league ${pct(lg.soul_share)}`, gap: s.soul_share - lg.soul_share, n: s.games });
    const top = topDrop(d);
    if (top && top.share != null && top.league_share != null && top.drops >= MIN_N) out.push({ chapter: 2, title: `They drop Herald ${top.lane === "river" ? "in the river" : top.lane}`, value: pct(top.share), vs: `of their drops · league ${pct(top.league_share)}`, gap: top.share - top.league_share, n: top.drops });
  }
  if (f) {
    const w = f.took, lg = f.league;
    if (w && lg && !w.low_data && w.ended_share != null && lg.ended_share != null) out.push({ chapter: 3, title: w.ended_share >= lg.ended_share ? "They close games with Baron" : "Baron rarely ends it for them", value: pct(w.ended_share), vs: `games ended in the buff · league ${pct(lg.ended_share)}`, gap: w.ended_share - lg.ended_share, n: w.barons });
    for (const p of f.phases) {
      if (p.win_share == null || p.low_data || p.wins + p.losses < MIN_N) continue;
      out.push({ chapter: 4, title: `${p.win_share >= 0.5 ? "They win" : "They lose"} ${PHASE_NAME[p.phase]?.toLowerCase()} fights`, value: pct(p.win_share), vs: "of decided fights · even is 50%", gap: p.win_share - 0.5, n: p.wins + p.losses });
    }
  }
  return out;
}

/** The three biggest gaps, at most one per chapter so the takeaways cover the map. */
function topGaps(all: Gap[]): Gap[] {
  const best = new Map<number, Gap>();
  for (const g of all) { const b = best.get(g.chapter); if (!b || Math.abs(g.gap) > Math.abs(b.gap)) best.set(g.chapter, g); }
  return [...best.values()].sort((a, b) => Math.abs(b.gap) - Math.abs(a.gap)).slice(0, 3);
}

const topDrop = (d: Dragons) => d.herald.lanes.filter((l) => l.drops > 0 && l.lane !== "other").sort((a, b) => (b.share ?? 0) - (a.share ?? 0))[0];

function Takeaways({ d, f }: { d: Dragons | null; f: Fights | null }) {
  const gaps = topGaps(gapsOf(d, f));
  if (!gaps.length) return null;
  return (
    <section className="ob-take" aria-label="Biggest differences from the league">
      {gaps.map((g, i) => (
        <div className="ob-tk" key={g.title}>
          <span className="ob-rank">{i + 1}{i === 0 ? " · biggest gap" : ""}</span>
          <b>{g.title}</b>
          <span className={`ob-gap num ${g.gap >= 0 ? "them" : "us"}`}>{g.value}</span>
          <span className="st-faint">{g.vs} · {pts(g.gap)} <N n={g.n} /></span>
        </div>
      ))}
    </section>
  );
}

interface ClockPin { no: number; name: string; t: number; lg: number | null; n: number | null; note: string }

/** Their objective timings on one axis, league ticks under them; hover a pin. */
function ObjectiveClock({ pins }: { pins: ClockPin[] }) {
  const { show, hide, node } = useTip();
  if (!pins.length) return null;
  const W = 1000, X0 = 30, X1 = 980, AX = 92;
  const X = (s: number) => X0 + (Math.min(2100, s) / 2100) * (X1 - X0);
  return (
    <section className="ob-clock">
      <span className="st-kicker">Their objective clock · red = them (median), grey tick = league</span>
      <svg viewBox={`0 0 ${W} 140`} role="img" aria-label="Their objective timings against the league">
        <line x1={X0} x2={X1} y1={AX} y2={AX} stroke="var(--line)" strokeWidth={2} />
        {Array.from({ length: 8 }, (_, i) => i * 5).map((m) => <text key={m} x={X(m * 60)} y={AX + 30} textAnchor="middle" className="st-tick">{m}:00</text>)}
        {pins.map((p, i) => {
          const y = i % 2 ? 26 : 50;
          const d = p.lg == null ? null : p.t - p.lg;
          return (
            <g key={p.name} className="st-pin them ob-pin" onMouseMove={(e) => show(e, <><b>{p.no} · {p.name}</b><br />them ~{clock(p.t)}{p.lg != null && <> · league ~{clock(p.lg)} ({d! < 0 ? `${clock(-d!)} earlier` : `${clock(d!)} later`})</>}{p.n != null && <> · n {p.n}</>}<br />{p.note}</>)} onMouseLeave={hide}>
              {p.lg != null && <line x1={X(p.lg)} x2={X(p.lg)} y1={AX - 10} y2={AX + 10} stroke="var(--muted)" strokeWidth={2} />}
              <line x1={X(p.t)} x2={X(p.t)} y1={y + 11} y2={AX} className="st-pin-stem" />
              <path d={diamond(X(p.t), y, 13)} className="st-pin-c" />
              <text x={X(p.t)} y={y + 4} textAnchor="middle" className="st-pin-n">{p.no}</text>
              <text x={X(p.t) + 16} y={y + 4} className="st-mark-label">{p.name} ~{clock(p.t)}</text>
            </g>
          );
        })}
      </svg>
      {node}
    </section>
  );
}

function clockPins(d: Dragons | null, f: Fights | null, plan: GamePlan | null | undefined): ClockPin[] {
  const out: Omit<ClockPin, "no">[] = [];
  const drake = plan?.phases.flatMap((p) => p.timings).find((tm) => tm.kind === "objective" && tm.objective === "dragon");
  if (drake) out.push({ name: "First drake", t: drake.t, lg: null, n: drake.n ?? null, note: drake.their_first_rate != null ? `They take it first ${pct(drake.their_first_rate)} of games.` : "Their usual first-drake time." });
  if (d) {
    const top = topDrop(d);
    const lgLane = top ? d.league_herald.lanes.find((l) => l.lane === top.lane) : null;
    if (top?.t_p50 != null) out.push({ name: "Herald release", t: top.t_p50, lg: lgLane?.t_p50 ?? null, n: top.drops, note: `${LANE_NAME[top.lane]} ${pct(top.share)} of their drops${top.conversion != null ? ` · a plate or tower falls after ${pct(top.conversion)}` : ""}.` });
    if (d.summary?.soul_s_p50 != null) out.push({ name: "Dragon soul", t: d.summary.soul_s_p50, lg: d.league?.soul_s_p50 ?? null, n: d.summary.soul_games, note: `They reach soul in ${pct(d.summary.soul_share)} of games (league ${pct(d.league?.soul_share)}).` });
  }
  if (f?.first?.first_s_p50 != null) out.push({ name: "First Baron", t: f.first.first_s_p50, lg: f.league_first?.first_s_p50 ?? null, n: f.first.games, note: `They take the first Baron in ${pct(f.first.took_first_share)} of games.` });
  return out.sort((a, b) => a.t - b.t).map((p, i) => ({ ...p, no: i + 1 }));
}

interface ChapterProps { no: number; when: string; title: React.ReactNode; text: React.ReactNode; options: React.ReactNode; children: React.ReactNode }

/** One numbered chapter: time, headline, story, our options, and the visual beside it. */
function Chapter({ no, when, title, text, options, children }: ChapterProps) {
  return (
    <section className="st-mod ob-ch">
      <span className="ob-no num">{no}</span>
      <div className="ob-txt">
        <span className="st-faint num">{when}</span>
        <h2 className="st-h2">{title}</h2>
        <p className="st-muted">{text}</p>
        <div className="ob-opt"><b>Our options:</b> {options}</div>
      </div>
      <div className="ob-viz">{children}</div>
    </section>
  );
}

function DragonsChapter({ d, no }: { d: Dragons; no: number }) {
  const on = useMounted(d);
  const { show, hide, node } = useTip();
  const s = d.summary, lg = d.league;
  const fight = d.fight_for.join(" and "), give = d.give_up.join(" and ");
  return (
    <Chapter no={no} when={s?.soul_s_p50 != null ? `first drake · soul ~${clock(s.soul_s_p50)}` : "first drake onward"}
      title={<>Dragons: {fight ? <>they fight for {fight}</> : "no element they clearly fight for"}{give ? <>, and give up {give}</> : ""}</>}
      text={s ? <>They take <b>{pct(s.first_drake_share)}</b> of first drakes (even 50%) and reach soul in <b>{pct(s.soul_share)}</b> of games (league {pct(lg?.soul_share)}). <N n={s.games} /></> : "No drake summary for them."}
      options={give ? <>a {give} map is the one to contest{fight ? <>; on a {fight} map, trade it for grubs or a plate</> : ""}.</> : fight ? <>on a {fight} map, expect a contest; trade it for grubs or a plate if we are not set up.</> : "drakes are not a clear priority for them; take them on our timers."}>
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
          <Kpi value={pct(s.first_drake_share)} label={<>first drake · even 50% <N n={s.games} /></>} />
          <Kpi value={pct(s.soul_share)} label={<>reach soul · league {pct(lg?.soul_share)}</>} />
          <Kpi value={s.elder_games ? pct(s.elder_share) : "–"} label={<>Elder · league {pct(lg?.elder_share)} <N n={s.elder_games} /></>} />
        </div>
      )}
      {node}
    </Chapter>
  );
}

function HeraldChapter({ d, no }: { d: Dragons; no: number }) {
  const on = useMounted(d);
  const h = d.herald;
  const top = topDrop(d);
  const max = Math.max(0.01, ...h.lanes.map((l) => l.share ?? 0));
  const where = top ? (top.lane === "river" ? "in the river" : top.lane) : "";
  return (
    <Chapter no={no} when={top?.t_p50 != null ? `~${clock(top.t_p50)} · Herald release` : "Herald"}
      title={top ? <>Herald: they drop it {where}{top.delay_p50 != null ? <>, about {clock(top.delay_p50)} after taking it</> : ""}</> : "Herald: no drops recorded"}
      text={top ? <>They release Herald <b>{where} {pct(top.share)}</b> of the time{top.t_p50 != null && <>, usually at <b>~{clock(top.t_p50)}</b></>}{top.conversion != null && <>. After a {where} drop a plate or tower falls <b>{pct(top.conversion)}</b> of the time</>}. <N n={h.drops} /></> : "No Herald drops recorded for them."}
      options={top && top.t_p50 != null ? <>keep {top.lane === "river" ? "mid" : top.lane}'s wave pushed and a ward on that side before ~{clock(Math.max(0, top.t_p50 - 60))}; or trade the other side of the map while it lands.</> : "nothing specific to prepare for."}>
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
    </Chapter>
  );
}

function BaronChapter({ f, no }: { f: Fights; no: number }) {
  const [view, setView] = useState<"took" | "gave">("took");
  const w = view === "took" ? f.took : f.gave;
  const t = f.took, lg = f.league;
  const first = f.first?.first_s_p50, lgFirst = f.league_first?.first_s_p50;
  const diff = first != null && lgFirst != null ? first - lgFirst : null;
  return (
    <Chapter no={no} when={first != null ? `~${clock(first)} · first Baron` : "Baron"}
      title={t ? <>Baron: with it they take {num(t.towers)} towers and end {pct(t.ended_share)} of games</> : "Baron: no Baron in their games"}
      text={<>{diff != null && <>Their first Baron is <b>~{clock(Math.abs(diff))} {diff < 0 ? "earlier" : "later"}</b> than the league's. </>}
        {t && <>With the buff: <b>{num(t.towers)} towers</b> (league {num(lg?.towers)}), gold swing <b>{gold(t.swing)}</b>. </>}
        {f.gave && <>When the other team has it, they lose <b>{num(f.gave.towers)} towers</b> and survive the buff <b>{pct(f.gave.ended_share != null ? 1 - f.gave.ended_share : null)}</b> of the time.</>}</>}
      options={first != null ? <>treat ~{clock(Math.max(0, first - 90))} onward as their Baron window: vision at the pit before they reset; if they get it, give outer towers and hold inhibitors.</> : "no Baron habit to prepare for."}>
      <span className="st-pills" role="group" aria-label="Who has Baron">
        <button type="button" aria-pressed={view === "took"} onClick={() => setView("took")}>They take it</button>
        <button type="button" aria-pressed={view === "gave"} onClick={() => setView("gave")}>Their opponent takes it</button>
      </span>
      {w ? (
        <div className="st-kpis">
          <Kpi value={num(w.towers)} label={<>{view === "took" ? "towers in 3 min" : "towers lost"} · league {num(lg?.towers)}</>} />
          <Kpi value={num(w.inhibitors)} label={<>{view === "took" ? "inhibitors" : "inhibitors lost"} · league {num(lg?.inhibitors)}</>} />
          <Kpi value={gold(w.swing)} label={<>gold swing <N n={w.swing_n} /></>} />
          <Kpi value={view === "took" ? num(w.kills) : num(w.kills_back)} label={view === "took" ? "kills while buffed" : "kills they get back"} />
        </div>
      ) : <p className="st-faint">No Baron in their games in this view.</p>}
      {w && <span className="st-faint"><N n={w.barons} lowData={w.low_data} label="Barons" /></span>}
    </Chapter>
  );
}

function FightsChapter({ f, no, onSwings }: { f: Fights; no: number; onSwings?: (() => void) | undefined }) {
  const on = useMounted(f);
  const { show, hide, node } = useTip();
  const Xp = (i: number) => 90 + i * 230;
  const Yp = (p: number | null) => 120 - ((Math.min(0.75, Math.max(0.25, p ?? 0.5)) - 0.25) / 0.5) * 100;
  const pts2 = f.phases.map((p, i) => [Xp(i), Yp(p.win_share)] as const);
  const known = f.phases.filter((p) => p.win_share != null);
  const weak = [...known].sort((a, b) => (a.win_share ?? 0) - (b.win_share ?? 0))[0];
  const strong = [...known].sort((a, b) => (b.win_share ?? 0) - (a.win_share ?? 0))[0];
  const top2 = [...f.after_win.next].filter((x) => x.share).sort((a, b) => (b.share ?? 0) - (a.share ?? 0)).slice(0, 2);
  const NEXT: Record<string, string> = { tower: "take a tower", dragon: "take dragon", baron: "take Baron", inhibitor: "take an inhibitor", reset: "reset" };
  return (
    <Chapter no={no} when="all game · teamfights"
      title={weak && strong && weak !== strong ? <>Teamfights: {pct(weak.win_share)} in {PHASE_NAME[weak.phase]?.toLowerCase()}, {pct(strong.win_share)} in {PHASE_NAME[strong.phase]?.toLowerCase()}</> : "Teamfights"}
      text={<>Fights won (3+ kills within 15 s, decided fights only) by phase, against 50%.{top2.length > 0 && <> After a fight they win, they {top2.map((x) => `${NEXT[x.next]} ${pct(x.share)}`).join(" or ")} within 60 s <N n={f.after_win.n} lowData={f.after_win.low_data} />.</>}</>}
      options={<>{weak && weak.win_share != null && weak.win_share < 0.5 ? <>look for fights in {PHASE_NAME[weak.phase]?.toLowerCase()}; </> : null}{strong && strong.win_share != null && strong.win_share > 0.5 ? <>in {PHASE_NAME[strong.phase]?.toLowerCase()}, fight with a numbers or vision edge. </> : null}
        {onSwings && <button type="button" className="st-link" onClick={onSwings}>See what they do after a fight → Swings</button>}</>}>
      <svg className="st-line" viewBox="0 0 640 150" role="img" aria-label="Fights won by phase">
        <line x1={40} x2={620} y1={Yp(0.5)} y2={Yp(0.5)} stroke="var(--muted)" strokeDasharray="4 4" />
        <text x={624} y={Yp(0.5) + 4} className="st-tick">50%</text>
        <path d={pts2.map(([x, y], i) => `${i ? "L" : "M"}${x} ${y}`).join(" ")} fill="none" stroke="var(--them)" strokeWidth={2.5} pathLength={100} className={`st-draw${on ? " on" : ""}`} />
        {f.phases.map((p, i) => (
          <g key={p.phase} className="st-mark" style={{ animationDelay: `${400 + i * 120}ms` }}
            onMouseMove={(e) => show(e, <><b>{PHASE_NAME[p.phase]}</b><br />won {p.wins} of {p.wins + p.losses} decided fights · {num(p.per_game, 2)} per game<br />time dead per death {p.dead_s ?? "n/a"} s · league {p.league_dead_s ?? "n/a"} s</>)} onMouseLeave={hide}>
            <circle cx={Xp(i)} cy={Yp(p.win_share)} r={7} fill="var(--them)" />
            <text x={Xp(i)} y={Yp(p.win_share) - 14} textAnchor="middle" className="st-point">{pct(p.win_share)}</text>
            <text x={Xp(i)} y={146} textAnchor="middle" className="st-dumb-label">{PHASE_NAME[p.phase]} · n {p.wins + p.losses}</text>
          </g>
        ))}
      </svg>
      {node}
    </Chapter>
  );
}

interface ObjectivesPageProps { dragons: Dragons | null; fights: Fights | null; plan?: GamePlan | null; onSwings?: () => void; map?: React.ReactNode }

/** Takeaways, the objective clock and the four chapters; full tables collapsed at the bottom. */
export function ObjectivesPage({ dragons, fights, plan, onSwings, map }: ObjectivesPageProps) {
  let no = 0;
  return (
    <div className={`st-page${map ? " st-obj" : ""}`}>
      <div className="st-mods">
        {!dragons && !fights && <p className="st-faint">Loading…</p>}
        <Takeaways d={dragons} f={fights} />
        <ObjectiveClock pins={clockPins(dragons, fights, plan)} />
        {dragons && <DragonsChapter d={dragons} no={++no} />}
        {dragons && <HeraldChapter d={dragons} no={++no} />}
        {fights && <BaronChapter f={fights} no={++no} />}
        {fights && <FightsChapter f={fights} no={++no} onSwings={onSwings} />}
        <details className="st-more"><summary>Full tables (soul win rates, Herald timing per lane, Baron both ways, death timers)</summary>
          {dragons && <DragonsPanel data={dragons} />}
          {fights && <BaronFightsPanel data={fights} />}
        </details>
      </div>
      {map && <div className="st-mapcol">{map}</div>}
    </div>
  );
}
