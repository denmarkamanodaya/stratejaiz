// Story upgrades (D-135, docs/design/story-upgrades-mock.html): the opponent thesis, the game
// shape curve and the mirror scorecard on the Match V2 report, and the data receipt chip.
import type { InsightsOut, S } from "../../services/api";
import { InfoTip } from "../ui/InfoTip";
import { N } from "../ui/N";

type Scorecard = S["ScorecardOut"];
type Receipt = NonNullable<S["Evidence"]["receipt"]>;
type Point = S["ShapePoint"];

/** One sentence plus up to three chapters, each pointing at the card it came from. */
export function ThesisBlock({ thesis, onCard }: { thesis: InsightsOut["thesis"]; onCard: (id: string) => void }) {
  if (!thesis) return null;
  return (
    <section className="th" aria-label="The story of this opponent">
      <p className="th-line">{thesis.text}</p>
      <div className="th-chapters">
        {thesis.chapters.map((c) => (
          <button key={c.phase} type="button" className={`th-chap ${c.tone}`} onClick={() => onCard(c.card_id)}>
            <span className="kicker">{c.label}</span>
            <b>{c.title}{c.certainty === "maybe" && <span className="cert maybe">maybe</span>}</b>
            <span className="st-faint">{c.headline} {c.n != null && <N n={c.n} lowData={c.low_data} />}</span>
          </button>
        ))}
      </div>
    </section>
  );
}

const W = 520, H = 200, PAD = 36;

/** Average gold lead at 10, 15, 20 and 25 minutes for both teams, against an even line. */
export function GameShape({ ours, theirs, usName, themName }: { ours: Scorecard; theirs: Scorecard; usName: string; themName: string }) {
  const os = ours.shape ?? [], tsh = theirs.shape ?? [];
  const pts = [...os, ...tsh];
  if (!tsh.length) return null;
  const lim = Math.max(500, ...pts.map((p) => Math.abs(p.gold_diff))) * 1.15;
  const x = (m: number) => PAD + ((m - 10) / 15) * (W - PAD * 2);
  const y = (g: number) => H / 2 - (g / lim) * (H / 2 - 18);
  const path = (sh: Point[]) => sh.map((p, i) => `${i ? "L" : "M"}${x(p.minute).toFixed(1)},${y(p.gold_diff).toFixed(1)}`).join(" ");
  // Where their lead turns into ours (first sign change of theirs minus ours), by straight lines.
  let cross: number | null = null;
  // Only minutes both curves have (a missing minute is not a 0 lead; audit L11).
  const both = tsh.flatMap((p) => { const o = os.find((q) => q.minute === p.minute); return o ? [{ minute: p.minute, d: p.gold_diff - o.gold_diff }] : []; });
  for (let i = 1; i < both.length; i++) {
    const p0 = both[i - 1]!, p1 = both[i]!;
    if ((p0.d > 0) !== (p1.d > 0)) { cross = p0.minute + (p1.minute - p0.minute) * (p0.d / (p0.d - p1.d)); break; }
  }
  const peak = tsh.reduce((m, p) => (p.gold_diff > m.gold_diff ? p : m), tsh[0]!);
  const k = (g: number) => `${g >= 0 ? "+" : "−"}${(Math.abs(g) / 1000).toFixed(1)}k`;
  return (
    <figure className="gs" aria-label="Game shape">
      <svg viewBox={`0 0 ${W} ${H + 22}`} role="img" aria-label={`Average gold lead by minute: ${themName} and ${usName}`}>
        <line x1={PAD} x2={W - PAD} y1={H / 2} y2={H / 2} className="gs-even" />
        {[10, 15, 20, 25].map((m) => <text key={m} x={x(m)} y={H + 16} textAnchor="middle" className="gs-ax">{m} min</text>)}
        <text x={PAD - 6} y={y(lim / 1.15) + 4} textAnchor="end" className="gs-ax">{k(lim / 1.15)}</text>
        <text x={PAD - 6} y={H / 2 + 4} textAnchor="end" className="gs-ax">0</text>
        <text x={PAD - 6} y={y(-lim / 1.15) + 4} textAnchor="end" className="gs-ax">{k(-lim / 1.15)}</text>
        {os.length > 0 && <path d={path(os)} className="gs-line us" />}
        <path d={path(tsh)} className="gs-line them" />
        {os.map((p) => <circle key={`u${p.minute}`} cx={x(p.minute)} cy={y(p.gold_diff)} r={4} className="gs-dot us"><title>{`${usName} ${k(p.gold_diff)} at ${p.minute}:00`}</title></circle>)}
        {tsh.map((p) => <circle key={`t${p.minute}`} cx={x(p.minute)} cy={y(p.gold_diff)} r={4} className="gs-dot them"><title>{`${themName} ${k(p.gold_diff)} at ${p.minute}:00`}</title></circle>)}
        <text x={x(peak.minute)} y={y(peak.gold_diff) - 10} textAnchor={peak.minute >= 25 ? "end" : peak.minute <= 10 ? "start" : "middle"} className="gs-note them">their peak {k(peak.gold_diff)} at {peak.minute}</text>
        {cross != null && <><circle cx={x(cross)} cy={H / 2} r={9} className="gs-cross" />
          <text x={x(cross)} y={H / 2 + 24} textAnchor="middle" className="gs-note gold">lines cross ~{Math.floor(cross)}:{String(Math.round((cross % 1) * 60)).padStart(2, "0")}</text></>}
      </svg>
      <figcaption className="gs-legend">
        <span><i className="them" />{themName} <N n={((theirs.shape_n ?? 0) ?? 0)} lowData={((theirs.shape_n ?? 0) ?? 0) < 10} /></span>
        <span><i className="us" />{usName} <N n={(ours.shape_n ?? 0)} lowData={(ours.shape_n ?? 0) < 10} /></span>
        <span className="st-faint">average gold lead · 0 = even</span>
      </figcaption>
    </figure>
  );
}

/** Both teams' area percentiles side by side, with the edge per area. */
export function MirrorScore({ ours, theirs, usName, themName }: { ours: Scorecard; theirs: Scorecard; usName: string; themName: string }) {
  return (
    <div className="mr" role="table" aria-label="Us against them, area by area">
      <div className="mr-head" role="row"><span className="us">{usName}</span><span /><span className="them">{themName}</span></div>
      {theirs.areas.map((a) => {
        const o = ours.areas.find((b) => b.key === a.key);
        const u = o?.percentile ?? null, t = a.percentile;
        const d = u != null && t != null ? u - t : null;
        const edge = d == null ? "no data" : Math.abs(d) < 8 ? "even" : d > 0 ? `our edge +${d}` : `their edge +${-d}`;
        return (
          <div key={a.key} className="mr-row" role="row" title={`${usName}: ${o?.display ?? "no data"} · ${themName}: ${a.display}`}>
            <span className="mr-l"><i style={{ width: `${(u ?? 0) * 0.82}%` }} /><small className="num">{u ?? "–"}</small></span>
            <span className="mr-mid"><b>{a.label}</b><span className={d == null || Math.abs(d) < 8 ? "st-faint" : d > 0 ? "us-c" : "them-c"}>{edge}</span></span>
            <span className="mr-r"><i style={{ width: `${(t ?? 0) * 0.82}%` }} /><small className="num">{t ?? "–"}</small></span>
          </div>
        );
      })}
      <span className="st-faint">Percentile against every team with 10+ games (50 = middle).</span>
    </div>
  );
}

/** Where a card's numbers come from: games, patch span, last game; amber when none are recent. */
export function ReceiptChip({ r, compact = false }: { r: Receipt | null | undefined; compact?: boolean }) {
  if (!r) return null;
  if (compact) {
    return <span className={`rc${r.fresh ? "" : " old"}`} title={`${r.games} games · patches ${r.patches}${r.last_game ? ` · last game ${r.last_game}` : ""}${r.fresh ? "" : " · none in the two newest patches"}`}><i aria-hidden="true" />{r.games} games · {r.patches}</span>;
  }
  return (
    <span className={`rc${r.fresh ? "" : " old"}`} title={r.fresh ? "Some of these games are from the two newest patches" : "None of these games are from the two newest patches"}>
      <i aria-hidden="true" />{r.games} games · patches {r.patches}{r.last_game ? ` · last game ${r.last_game}` : ""}
    </span>
  );
}

type Changes = S["ChangesOut"];

/** Recent patches against earlier ones: up to three rate changes and new picks (D-137). */
export function ChangeTiles({ data }: { data: Changes | null }) {
  if (!data || (!data.items.length && !(data.new_picks ?? []).length)) return null;
  const tiles = data.items.slice(0, 3);
  const pick = (data.new_picks ?? [])[0];
  return (
    <div className="ch" aria-label="What changed">
      <span className="kicker">What changed · recent patches against before <InfoTip label="About what changed" text={`Recent = their last 3 patches with games (${data.recent}). Before = every earlier patch (${data.before}). Each tile compares how often something happened in those two windows. Clear = the change's 95% range stays away from zero; maybe = it could be chance. n = games in each window.`} /></span>
      <div className="ch-grid">
        {tiles.map((i) => {
          const vals = i.series.filter((p) => p.value != null);
          const pts = vals.map((p, k) => `${(k / Math.max(1, vals.length - 1)) * 120},${34 - (p.value ?? 0) * 30}`).join(" ");
          const up = i.delta > 0;
          return (
            <div key={i.kind} className="ch-tile" title={`95% range of the change: ${Math.round(i.ci_low * 100)} to ${Math.round(i.ci_high * 100)} points`}>
              <span className="st-faint">{i.label}</span>
              <span className="ch-v num">{Math.round(i.recent * 100)}% <span className={up ? "us-c" : "them-c"}>{up ? "▲" : "▼"} {Math.abs(Math.round(i.delta * 100))}</span>
                <span className={`cert ${i.certainty}`}>{i.certainty}</span></span>
              <svg viewBox="0 0 120 36" aria-hidden="true"><polyline points={pts} fill="none" className={up ? "ch-up" : "ch-down"} /></svg>
              <span className="st-faint">was {Math.round(i.before * 100)}% · <N n={i.n_recent} lowData={i.n_recent < 10} /> recent · <N n={i.n_before} lowData={i.n_before < 10} /> before</span>
            </div>
          );
        })}
        {pick && (
          <div className="ch-tile">
            <span className="st-faint">New in their pool</span>
            <span className="ch-v">{pick.champion}</span>
            <span className="st-faint">{pick.picks} of their last {pick.role_games} {pick.role} games, none before <N n={pick.role_games} lowData={pick.low_data} /></span>
          </div>
        )}
      </div>
    </div>
  );
}

type Paths = S["WinPathsOut"];
const ACTION: Record<string, string> = {
  dragon: "Take dragon", baron: "Take Baron", herald: "Take Rift Herald", grubs: "Take void grubs",
  tower_top: "Plates / tower top", tower_mid: "Plates / tower mid", tower_bot: "Plates / tower bot",
  reset_farm: "Reset and farm", skirmish: "Win a skirmish",
};
const clockOf = (s: number) => `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;

/** Three routes to a win with the win chance once each lands and the planner's line (D-137). */
export function WinPaths({ data, chosen, onChoose }: { data: Paths | null; chosen: string | null; onChoose: (k: string) => void }) {
  if (!data) return null;
  const pick = chosen ?? data.best;
  const route = data.routes.find((r) => r.key === pick) ?? data.routes[0]!;
  const X = (s: number) => 20 + (s / 2100) * 720;
  return (
    <section className="wp" aria-label="Win paths">
      <span className="kicker">Win paths · our win chance once each route lands</span>
      <div className="wp-grid">
        {data.routes.map((r) => (
          <button key={r.key} type="button" className="wp-card" aria-pressed={r.key === pick} onClick={() => onChoose(r.key)}>
            <span className="kicker">{r.label}{r.key === data.best ? " · highest" : ""}</span>
            <span className="wp-p num">{Math.round(r.wp_start * 100)}% <small className="st-faint">at {clockOf(r.t)}</small></span>
            <span className="wp-bar"><i style={{ width: `${r.wp_start * 100}%` }} /></span>
            <span className="st-faint">Up to {Math.round(r.wp * 100)}% if the planner's moves below also land <N n={r.n} lowData={r.n < 10} /></span>
            <ol>{r.steps.map((s, k) => <li key={k}>{clockOf(s.t)} {ACTION[s.action] ?? s.action} <N n={s.n} lowData={s.n < 10} /></li>)}</ol>
          </button>
        ))}
      </div>
      <svg className="wp-line" viewBox="0 0 760 64" role="img" aria-label={`Route ${route.label} on the clock`}>
        <line x1="20" x2="740" y1="34" y2="34" className="wp-axis" />
        {[0, 600, 1200, 1800].map((s) => <text key={s} x={X(s)} y="60" className="wp-ax">{s / 60}:00</text>)}
        <circle cx={X(route.t)} cy="34" r="9" className="wp-land" />
        {route.steps.map((s, k) => <g key={k}><circle cx={X(s.t)} cy="34" r="6" className="wp-step" /><text x={X(s.t)} y={k % 2 ? 54 : 18} textAnchor="middle" className="wp-lab">{ACTION[s.action] ?? s.action}</text></g>)}
      </svg>
    </section>
  );
}
