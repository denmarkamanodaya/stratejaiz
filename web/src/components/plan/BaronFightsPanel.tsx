import { useState } from "react";
import type { Fights } from "../../services/api";
import { clock, pct } from "../../lib/format";
import { N } from "../ui/N";

const PHASE_NAME: Record<string, string> = { laning: "Laning 0–14", mid: "Mid 14–26", late: "Late 26+" };
const NEXT_NAME: Record<string, string> = { tower: "Tower", dragon: "Dragon", baron: "Baron", inhibitor: "Inhibitor", reset: "Reset" };
type Win = NonNullable<Fights["took"]>;

const num = (v: number | null | undefined, d = 1) => (v == null ? "n/a" : v.toFixed(d));
const gold = (v: number | null | undefined) => (v == null ? "n/a" : `${v >= 0 ? "+" : "−"}${(Math.abs(v) / 1000).toFixed(1)}k`);

/** Baron buff window and teamfight habits for their team (D-117, docs/design/baron-fights-mock.html). */
export function BaronFightsPanel({ data }: { data: Fights }) {
  const [view, setView] = useState<"took" | "gave">("took");
  const w = view === "took" ? data.took : data.gave;
  const lg = data.league;
  const rows: [string, (x: Win) => string, (x: Win) => number | null, boolean][] = view === "took"
    ? [["Towers taken", (x) => num(x.towers), (x) => x.towers, true], ["Inhibitors taken", (x) => num(x.inhibitors), (x) => x.inhibitors, true],
      ["Gold swing", (x) => gold(x.swing), (x) => x.swing, true], ["Game ended in the buff", (x) => pct(x.ended_share), (x) => x.ended_share, true],
      ["Kills while buffed", (x) => num(x.kills), (x) => x.kills, true]]
    : [["Towers lost", (x) => num(x.towers), (x) => x.towers, false], ["Inhibitors lost", (x) => num(x.inhibitors), (x) => x.inhibitors, false],
      ["Gold swing against them", (x) => gold(x.swing), (x) => x.swing, false], ["Game lost in the buff", (x) => pct(x.ended_share), (x) => x.ended_share, false],
      ["Kills they get back", (x) => num(x.kills_back), (x) => x.kills_back, true]];
  const head = !w ? "No Baron in their games in this view." : view === "took"
    ? `They convert Baron into ${num(w.towers)} towers and ${num(w.inhibitors)} inhibitors, and end the game during the buff ${pct(w.ended_share)} of the time.`
    : `When the other team takes Baron, they lose ${num(w.towers)} towers (league ${num(lg?.towers)}) and survive the buff ${pct(w.ended_share != null ? 1 - w.ended_share : null)} of the time.`;
  const phases = data.phases;
  const best = [...phases].filter((p) => p.win_share != null && !p.low_data).sort((a, b) => (b.win_share ?? 0) - (a.win_share ?? 0));
  const fightHead = best.length >= 2
    ? `They win ${pct(best[0]!.win_share)} of ${PHASE_NAME[best[0]!.phase]?.toLowerCase()} fights and ${pct(best[best.length - 1]!.win_share)} in ${PHASE_NAME[best[best.length - 1]!.phase]?.toLowerCase()}.`
    : "Too few decided fights to compare phases.";
  return (
    <section className="panel">
      <div className="ph"><h2>Baron and teamfights</h2><span className="meta">{data.team} vs the league · options, not orders</span></div>
      <div className="bf-cols">
        <div className="dh-box">
          <div className="ph" style={{ margin: 0 }}>
            <span className="lbl">Baron buff window (3:00)</span>
            <span className="seg" role="group" aria-label="Who has Baron">
              <button type="button" aria-pressed={view === "took"} onClick={() => setView("took")}>When they take it</button>
              <button type="button" aria-pressed={view === "gave"} onClick={() => setView("gave")}>When the other team takes it</button>
            </span>
          </div>
          <span className="gp-goal">{head}</span>
          {w && (
            <>
              <div className="bf-window">
                <span className="bf-buff" />
                <span className="bf-tick" style={{ left: "22%" }}><b className="num">{num(w.towers)}</b><span className="meta">{view === "took" ? "towers" : "towers lost"}</span></span>
                <span className="bf-tick" style={{ left: "50%" }}><b className="num">{num(w.inhibitors)}</b><span className="meta">{view === "took" ? "inhibitors" : "inhibitors lost"}</span></span>
                <span className="bf-tick" style={{ left: "78%" }}><b className="num">{gold(w.swing)}</b><span className="meta">gold swing</span></span>
                <span className="bf-axis"><span>Baron taken</span><span>1:00</span><span>2:00</span><span>buff ends 3:00</span></span>
              </div>
              <div className="bf-cmp head"><span>During the buff</span><span>{data.team}</span><span>League</span><span>n</span></div>
              {rows.map(([label, show, val, higherBetter]) => {
                const a = val(w); const b = lg ? val(lg) : null;
                const same = a == null || b == null || show(w) === show(lg!) || Math.abs(a - b) <= Math.abs(b) * 0.03;
                const good = a != null && b != null && (higherBetter ? a > b : a < b);
                return (
                  <div className="bf-cmp" key={label}><span>{label}</span><b className={`num ${same ? "" : good ? "pos" : "neg"}`}>{show(w)}</b>
                    <span className="num meta">{lg ? show(lg) : "n/a"}</span><N n={label.startsWith("Gold") ? w.swing_n : w.barons} lowData={w.low_data} /></div>
                );
              })}
            </>
          )}
          {data.first && (
            <div className="dh-facts" style={{ gridTemplateColumns: "repeat(2, minmax(0, 1fr))" }}>
              <div><span className="lbl">First Baron taken</span><b className="num">{pct(data.first.took_first_share)}</b>
                <span className="meta">of their games with a Baron · league 50% <N n={data.first.games} lowData={data.first.low_data} /></span></div>
              <div><span className="lbl">Their first Baron</span><b className="num">{data.first.first_s_p50 != null ? clock(data.first.first_s_p50) : "n/a"}</b>
                <span className="meta">median · league {data.league_first?.first_s_p50 != null ? clock(data.league_first.first_s_p50) : "n/a"}</span></div>
            </div>
          )}
          <span className="meta">Gold swing = change in the gold lead from Baron to the buff's end (games that lasted that long).</span>
        </div>
        <div className="dh-box">
          <span className="lbl">Teamfights (3+ kills within 15 s of each other)</span>
          <span className="gp-goal">{fightHead}</span>
          <div className="bf-phases">
            {phases.map((p) => (
              <div key={p.phase}>
                <span className="lbl">{PHASE_NAME[p.phase]}</span>
                <b className={`num ${(p.win_share ?? 0.5) >= 0.5 ? "pos" : "neg"}`}>{pct(p.win_share)}</b>
                <span className="bf-fbar"><i style={{ width: `${(p.win_share ?? 0) * 100}%` }} /></span>
                <span className="meta">fights won · {num(p.per_game, 2)} per game <N n={p.wins + p.losses} lowData={p.low_data} /></span>
                <span className="meta">time dead per death {p.dead_s ?? "n/a"} s · league {p.league_dead_s ?? "n/a"} s</span>
              </div>
            ))}
          </div>
          <span className="lbl">After a fight they win, within 60 s</span>
          {data.after_win.next.map((x) => (
            <div className="dh-lane" key={x.next}><span>{NEXT_NAME[x.next]}</span>
              <span className="dh-lb"><i style={{ width: `${(x.share ?? 0) * 100}%`, background: "var(--them)" }} /></span>
              <span className="num">{pct(x.share)} <span className="meta">league {pct(data.league_after_win.next.find((y) => y.next === x.next)?.share)}</span></span>
              <N n={x.n} lowData={x.n < 10} /></div>
          ))}
          <span className="lbl">After an ace (5 of one team down)</span>
          <span className="meta">{data.after_ace.n ? data.after_ace.next.filter((x) => x.next !== "reset" && x.n).map((x) => `${NEXT_NAME[x.next]} ${pct(x.share)}`).join(" · ") || "Mostly a reset" : "No aces recorded."} <N n={data.after_ace.n} lowData={data.after_ace.low_data} /></span>
          <span className="meta">Won fight = more kills than deaths in it; even fights count for neither side, so the league is 50%. Turn on "Fight areas" on the map to see where they fight.</span>
        </div>
      </div>
    </section>
  );
}
