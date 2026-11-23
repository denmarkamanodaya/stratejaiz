import { pct, ROLE_LABEL } from "../../lib/format";
import type { DraftScore } from "../../services/api";
import { Portrait } from "../Icons";

type Lane = NonNullable<DraftScore["roles"][number]["lane"]>;
type Form = Lane["form_ours"];

const pts = (v: number) => `${v >= 0 ? "+" : "−"}${Math.abs(Math.round(v * 100))} pts`;

function Side({ f, champion, them }: { f: Form; champion: string; them?: boolean }) {
  return (
    <div className={`lt-side${them ? " them" : ""}`}>
      <div className="lt-side-h"><Portrait name={champion} side={them ? "them" : "us"} /><b>{champion}</b></div>
      {f.source === "none" ? <span className="meta">No record on it yet</span> : (
        <>
          <span className="lt-rec num">{f.wins}/{f.games} <span className="meta">{f.source === "player" ? "player" : "team"} games</span></span>
          <span className="meta">own average {pct(f.overall_wr)}</span>
          <span className={`lt-form ${f.form > 0 ? "pos" : f.form < 0 ? "neg" : ""}`}>form {pts(f.form)}</span>
        </>
      )}
    </div>
  );
}

/** Designed breakdown of a lane estimate for the [i] tooltip (D-109). */
export function LaneTip({ lane, role, ours, theirs }: { lane: Lane; role: string; ours: string; theirs: string }) {
  const total = lane.n + lane.prior_weight;
  const matchupShare = total ? lane.n / total : 1;
  const verdict = lane.p_win >= 0.5 ? "us" : "them";
  return (
    <span className="lt">
      <span className="lt-head">
        <span className="lbl">{ROLE_LABEL[role]} lane estimate</span>
        <span className={`lt-big num ${verdict}`}>{pct(lane.p_win, 1)}</span>
        <span className="lt-chips"><span className="src">{lane.source}</span><span className="n">basis {lane.basis_games} games</span>
          {!lane.counted && <span className="chip-level low">not counted</span>}</span>
      </span>
      <span className="lt-row">
        <span className="lbl">Matchup history</span>
        <span><b className="num">{lane.n}</b> pro games of {ours} vs {theirs} · model says <b className="num">{pct(lane.p_matchup)}</b></span>
      </span>
      <span className="lt-sides">
        <Side f={lane.form_ours} champion={ours} />
        <span className="lt-vs">vs</span>
        <Side f={lane.form_theirs} champion={theirs} them />
      </span>
      <span className="lt-row">
        <span className="lbl">Players' form says</span>
        <span><b className="num">{pct(lane.prior)}</b> for us (counted as {lane.prior_weight} games)</span>
      </span>
      <span className="lt-mix" aria-label="How much each source weighs">
        <span className="lt-mix-bar"><i style={{ width: `${matchupShare * 100}%` }} /></span>
        <span className="lt-mix-lbl"><span>Matchup {Math.round(matchupShare * 100)}%</span><span>Form {Math.round((1 - matchupShare) * 100)}%</span></span>
      </span>
      <span className="lt-foot">
        {lane.prior_weight === 0 ? "Only the matchup history is used." : lane.n === 0
          ? "No matchup history yet, so the players' form decides the estimate."
          : lane.n < 10 ? `Only ${lane.n} matchup games, so the players' form carries real weight.`
          : `${lane.n} matchup games outweigh the form estimate.`}
        {" "}Form = how much better a player does on this champion than their own average.
      </span>
    </span>
  );
}
