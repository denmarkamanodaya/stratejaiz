import { ACTION_LABEL, clock, kGold, pct, ROLE_LABEL, signedPts } from "../../lib/format";
import { OBJ_LABEL, SPIKE_LABEL } from "../../lib/markers";
import { type Phase, phaseGoal } from "../../lib/plan";
import { ChampImg } from "../Icons";
import { ActionIcon } from "../ui/Icon";
import { InfoTip } from "../ui/InfoTip";
import { N } from "../ui/N";

const LOW_OPTION_N = 30; // same flag as the minute-detail options (P7)

interface PhaseColumnsProps { phases: Phase[]; current: string; onSelect: (p: Phase) => void }

/** Three phase columns: goal, best option (all options in [i]), key timings, danger, gold check. */
export function PhaseColumns({ phases, current, onSelect }: PhaseColumnsProps) {
  return (
    <section className="panel">
      <div className="ph"><h2>Phase plan</h2><span className="meta">Click a phase to show it on the map and the timeline · the what-if toggles rewrite it</span></div>
      <div className="gp-phases">
        {phases.map((p, i) => <PhaseCard key={p.key} phase={p} index={i} on={p.key === current} onSelect={onSelect} />)}
      </div>
    </section>
  );
}

function PhaseCard({ phase: p, index, on, onSelect }: { phase: Phase; index: number; on: boolean; onSelect: (p: Phase) => void }) {
  const [best, runner] = p.options;
  return (
    <div className={`gp-phase p${index}${on ? " on" : ""}`} onClick={(e) => { if (!(e.target as HTMLElement).closest(".info")) onSelect(p); }}>
      <div className="gp-phase-h">
        <button type="button" className="gp-phase-name" onClick={() => onSelect(p)} aria-pressed={on}>{p.name}</button>
        <span className="meta num">{clock(p.from_s)}–{p.key === "late" ? "end" : clock(p.to_s)}</span>
      </div>
      {p.scenario_applied && <span className="gp-applied">What-if applied · plan from {clock(p.decision_s)}</span>}
      <div className="gp-blk"><span className="lbl">Goal</span><span className="gp-goal">{phaseGoal(p)}</span></div>
      <div className="gp-blk">
        <span className="lbl">Best option at {clock(p.decision_s)}</span>
        {best ? (
          <div className="gp-best">
            <span className="aicon"><ActionIcon action={best.action} /></span>
            <div>
              <b>{ACTION_LABEL[best.action] ?? best.action}</b>
              <span className="meta">{runner ? <>Runner-up: {ACTION_LABEL[runner.action] ?? runner.action} ({signedPts(runner.dwp)})</> : "No runner-up with enough games"}</span>
            </div>
            <span className={`dwp ${best.dwp >= 0 ? "pos" : "neg"}`}>{signedPts(best.dwp)}<small><N n={best.n} lowData={best.n < LOW_OPTION_N} /></small></span>
          </div>
        ) : <span className="meta">No option has enough similar pro states here.</span>}
        <span className="gp-more"><span className="meta">All options and the pros' line</span><InfoTip label="All options" wide><OptionsCard phase={p} /></InfoTip></span>
      </div>
      <div className="gp-blk">
        <span className="lbl">Key timings</span>
        {p.timings.length === 0 && <span className="meta">No objective or item spike in this phase.</span>}
        {p.timings.map((t) => (
          <div className="gp-tl" key={`${t.kind}-${t.t}-${t.objective ?? t.champion}`}>
            <span className="t num">{clock(t.t)}</span>
            {t.kind === "objective"
              ? <span>{OBJ_LABEL[t.objective ?? ""] ?? t.objective}{t.their_first_rate != null && <> · they take it first {pct(t.their_first_rate)}</>}</span>
              : t.kind === "drop"
                ? <span className="them-c">They usually release Herald {t.lane === "river" ? "in the river" : t.lane} · {pct(t.share)} of drops</span>
                : <span className={t.team === "ours" ? "us-c" : "them-c"}>{t.team === "ours" ? "Our" : "Their"} {t.champion} {SPIKE_LABEL[t.spike ?? ""] ?? t.spike}</span>}
            {t.n != null ? <N n={t.n} /> : <span />}
          </div>
        ))}
      </div>
      <Danger phase={p} />
      {p.gold.length > 0 && (
        <div className="gp-blk">
          <span className="lbl">Gold check by {clock(p.to_s)}</span>
          <div className="gp-gold">
            {p.gold.map((g) => (
              <span key={g.role} title={`${g.champion}: median gold at ${clock(p.to_s)}`}>
                <span className="gp-mini"><ChampImg name={g.champion} /></span>{ROLE_LABEL[g.role]} <b className="num">{kGold(g.gold_p50)}</b> <N n={g.n} lowData={g.low_data} />
              </span>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}

function Danger({ phase: p }: { phase: Phase }) {
  const d = p.danger;
  const theirs = p.windows.theirs;
  if (!d.jungler && !d.first_gank && d.their_spikes.length === 0 && theirs.length === 0) return null;
  return (
    <div className="gp-danger">
      <span className="lbl">Danger</span>
      {d.first_gank && <span>Their first gank peaks in {d.first_gank.lane} lane at ~{clock(d.first_gank.t)} ({pct(d.first_gank.p)} of games) <N n={d.first_gank.n} lowData={d.first_gank.low_data} /></span>}
      {d.jungler && <span>At {clock(d.jungler.t)} their jungler is most often in {d.jungler.label} ({pct(d.jungler.p)}) <N n={d.jungler.n} lowData={d.jungler.low_data} /></span>}
      {d.their_spikes.map((s) => <span key={`${s.champion}-${s.spike}`}>Their {s.champion} {SPIKE_LABEL[s.spike] ?? s.spike} at ~{clock(s.t)}</span>)}
    </div>
  );
}

function OptionsCard({ phase: p }: { phase: Phase }) {
  const replies = p.line.steps[0]?.replies ?? [];
  return (
    <span className="gp-opts">
      <span className="lbl">All options at {clock(p.decision_s)}</span>
      {p.options.map((o, i) => (
        <span className="gp-opt" key={o.action}>
          <span className="num">{i + 1}</span>
          <span>{ACTION_LABEL[o.action] ?? o.action}<span className="meta"> · {pct(o.share_of_similar_teams)} of similar teams chose it</span></span>
          <span className={`num ${o.dwp >= 0 ? "pos" : "neg"}`}>{signedPts(o.dwp)} <N n={o.n} lowData={o.n < LOW_OPTION_N} /></span>
        </span>
      ))}
      {p.line.steps.length > 0 && (
        <span className="gp-line"><span className="lbl">Pros' line</span>
          {p.line.steps.map((s) => <span key={`${s.t}-${s.action}`}>{clock(s.t)} {ACTION_LABEL[s.action] ?? s.action}</span>)}
        </span>
      )}
      {replies.length > 0 && (
        <span className="gp-line"><span className="lbl">Their usual reply</span>
          {replies.map((r) => <span key={r.reply}>{ACTION_LABEL[r.reply] ?? r.reply} {pct(r.p)} <N n={r.n} lowData={r.fallback || r.n < 10} /></span>)}
        </span>
      )}
      <span className="meta">Δ = change in win chance in similar pro games. {p.caveat} Close numbers mean the choice is open.</span>
    </span>
  );
}
