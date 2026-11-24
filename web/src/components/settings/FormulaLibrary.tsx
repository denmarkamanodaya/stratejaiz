// Formula library (D-152): every number the app shows as a formula, its source and a calculator.
// The arithmetic lives in lib/formulas (one copy); Settings values feed the formulas live.
import { useMemo, useState } from "react";
import * as F from "../../lib/formulas";
import { pct } from "../../lib/format";
import type { SettingsIO } from "../../services/api";

type Full = Required<{ [K in keyof SettingsIO]: NonNullable<SettingsIO[K]> }>;
type Inputs = Record<string, number>;
interface Result { main: string; lines: [string, string][] }
interface Formula { group: "Draft" | "Game plan" | "Certainty" | "Swings"; name: string; where: string[]; text: (s: Full) => string; inputs: [string, string, number][]; run: (i: Inputs, s: Full) => Result; src: string }

const sig = (v: number, d = 2) => `${v >= 0 ? "+" : "−"}${Math.abs(v).toFixed(d)}`;
const pts = (v: number) => `${sig(v * 100, 1)} pts`;

const FORMULAS: Formula[] = [
  { group: "Draft", name: "Usage score", where: ["Scout · They usually pick", "Draft · quick-load"], src: "advise/usage.py · settings.UsageSettings",
    text: (s) => `score = 100 × (${s.usage.weight_win_rate} × (W + ${s.usage.prior_games}·L)/(G + ${s.usage.prior_games}) + ${(1 - s.usage.weight_win_rate).toFixed(2)} × min(G, ${s.usage.games_cap})/${s.usage.games_cap})`,
    inputs: [["G", "games", 7], ["W", "wins", 5], ["L", "champion average", 0.5]],
    run: (i, s) => { const r = F.usageScore(i.G!, i.W!, i.L!, s.usage); return { main: r.score.toFixed(1), lines: [["win rate counted", pct(r.shrunk, 1)], ["volume", pct(r.volume)]] }; } },
  { group: "Draft", name: "Lane estimate", where: ["Draft · lane column", "Settings · lane preview"], src: "advise/lane_estimate.py blend",
    text: (s) => `lane = (n·p_matchup + W·prior)/(n + W),  W = min(f_ours, f_theirs, ${s.lane.form_prior_games})\nprior = 0.5 + side edge + (form_ours − form_theirs)/2, clamped 0.05…0.95`,
    inputs: [["n", "matchup games", 4], ["pm", "matchup %", 0.58], ["prior", "form prior", 0.54], ["fo", "form games ours", 12], ["ft", "form games theirs", 8], ["pe", "side's neutral lane", 0.527]],
    run: (i, s) => { const r = F.laneEstimate(i.n!, i.pm!, i.prior!, i.fo!, i.ft!, s.lane.form_prior_games); const fair = F.fairLane(r.p, i.pe!); return { main: pct(r.p, 1), lines: [["W", String(r.w)], ["counts (n + W ≥ 10)", r.counted ? "yes" : "no"], ["side-neutral lane", pct(fair, 1)], ["answers theirs", r.counted && fair >= s.lane.cover_threshold ? "yes" : "no"]] }; } },
  { group: "Draft", name: "Side record shrink", where: ["Draft · How is this computed?"], src: "advise/certainty.py shrink",
    text: () => "rate = (W + K·L) / (G + K)",
    inputs: [["W", "team wins on side", 50], ["G", "team games on side", 69], ["L", "league rate on side", 0.527], ["K", "K (EB strength)", 10.5]],
    run: (i) => ({ main: pct(F.shrink(i.W!, i.G!, i.L!, i.K!), 1), lines: [["raw", pct(i.G ? i.W! / i.G : 0, 1)]] }) },
  { group: "Draft", name: "EB strength K", where: ["Draft start", "Scorecard percentiles"], src: "advise/certainty.py eb_strength",
    text: () => "τ² = variance − m(1−m)·mean(1/G)\nK = m(1−m)/τ² − 1, clamped 2…400 (400 when τ² ≤ 0)",
    inputs: [["m", "mean rate", 0.5], ["v", "observed variance", 0.012], ["ig", "mean of 1/games", 0.02]],
    run: (i) => { const r = F.ebStrength(i.m!, i.v!, i.ig!); return { main: r.k.toFixed(1), lines: [["τ² (true spread)", r.tau2.toFixed(4)]] }; } },
  { group: "Draft", name: "Team-strength start", where: ["Draft · ring with no picks"], src: "advise/team_start.py team_start",
    text: (s) => `start = σ( logit P_side + logit rate_us − logit L_us + logit(1−rate_them) − logit(1−L_them) )${s.draft.use_team_records ? "" : "\nteam records are OFF in Settings: start = P_side"}`,
    inputs: [["ps", "P_side", 0.525], ["ru", "rate us (shrunk)", 0.65], ["lu", "league on our side", 0.527], ["rt", "rate them (shrunk)", 0.58], ["lt", "league on their side", 0.473]],
    run: (i, s) => { const r = F.teamStart(i.ps!, i.ru!, i.lu!, i.rt!, i.lt!, s.draft.use_team_records); return { main: pct(r.start, 1), lines: [["side term", sig(r.side)], ["us term", sig(r.us)], ["them term", sig(r.them)], ["their view", pct(1 - r.start, 1)]] }; } },
  { group: "Draft", name: "Linked-teams gate", where: ["Draft · coverage line"], src: "advise/team_start.py coverage",
    text: (s) => `linked = team records on AND (shared opponents ≥ ${s.draft.min_shared_opponents} OR head-to-head ≥ 1)`,
    inputs: [["so", "shared opponents", 0], ["h2h", "head-to-head games", 0]],
    run: (i, s) => { const ok = F.linked(i.so!, i.h2h!, s.draft.min_shared_opponents, s.draft.use_team_records); return { main: ok ? "linked" : "side only", lines: [["team records", ok ? "compared" : "not compared"]] }; } },
  { group: "Draft", name: "Draft win chance", where: ["Draft · ring"], src: "advise/draft_chance.py",
    text: () => "p_even = σ(M2 intercept) on blue, 1 − that on red   (the side's neutral lane)\nwin chance = σ( logit(start) + ⅕ × Σ over counted lanes [ logit(lane) − logit(p_even) ] )\nthe side counts once (in start); uncounted lanes add 0; a favoured pick never lowers it",
    inputs: [["s", "start", 0.525], ["pe", "side's neutral lane", 0.527], ["l1", "lane 1 (counted)", 0.58], ["l2", "lane 2 (counted)", 0.51], ["l3", "lane 3 (counted)", 0.55]],
    run: (i) => { const r = F.draftWinChance(i.s!, [i.l1!, i.l2!, i.l3!].map((p) => ({ p, counted: true })), i.pe!); return { main: pct(r.chance, 1), lines: [["lane edge", pts(r.edge)]] }; } },
  { group: "Game plan", name: "Option value and Δ win", where: ["Play the plan · options", "Game story · pins"], src: "planner/options.py root_options · docs/08-turnaround.md §4",
    text: () => "Δᵢ = M1(sᵢ at t + 3 min) − M1(sᵢ at t)   (each similar moment's own change)\nΔ win(a) = mean over 300 similar moments of [ Q(sᵢ,a) + 1[aᵢ=a]/π(a|sᵢ) × (Δᵢ − Q(sᵢ,a)) ]\nif it lands = win now + Δ win(a)",
    inputs: [["now", "win now", 0.53], ["d", "Δ win(a)", 0.09]],
    run: (i) => ({ main: pct(i.now! + i.d!, 1), lines: [["Δ win", pts(i.d!)]] }) },
  { group: "Game plan", name: "Expected win after their answer", where: ["Play the plan · numbers drawer"], src: "components/plan/story/OptionExplain.tsx",
    text: () => "expected = Σ how often × win after ÷ Σ how often",
    inputs: [["p1", "answer 1 how often", 0.45], ["w1", "win after 1", 0.66], ["p2", "answer 2 how often", 0.3], ["w2", "win after 2", 0.58], ["p3", "answer 3 how often", 0.25], ["w3", "win after 3", 0.68]],
    run: (i) => { const r = F.expectedAfter([{ p: i.p1!, wp: i.w1! }, { p: i.p2!, wp: i.w2! }, { p: i.p3!, wp: i.w3! }]); return { main: r.expected == null ? "–" : pct(r.expected, 1), lines: [["shares sum", pct(r.sum)]] }; } },
  { group: "Game plan", name: "Story curve", where: ["Game story · curve"], src: "lib/formulas.ts curveAt",
    text: () => `flat between moves; after a move at t: wp(t+u) = wp + (wp_after − wp) × s(u/${F.RISE_S} s),  s(x) = x²(3 − 2x)\neach phase starts again from its own state at 6:00 / 15:00 / 26:00 (no chain across phases)`,
    inputs: [["a", "before", 0.53], ["b", "after", 0.62], ["u", "seconds after move", 45]],
    run: (i) => ({ main: pct(F.curveAt([{ t: 0, wp: i.a! }, { t: 0, wp: i.b! }], i.u!), 1), lines: [["window", `${F.RISE_S} s`]] }) },
  { group: "Certainty", name: "Wilson 95% interval", where: ["Insight cards", "Every rate with n"], src: "advise/certainty.py wilson",
    text: () => "centre = (p + z²/2n)/(1 + z²/n) · half = z·√(p(1−p)/n + z²/4n²)/(1 + z²/n),  z = 1.96",
    inputs: [["w", "wins", 12], ["n", "games", 20]],
    run: (i) => { const [lo, hi] = F.wilson(i.w!, i.n!); return { main: `${pct(lo)} – ${pct(hi)}`, lines: [["rate", pct(i.n ? i.w! / i.n : 0, 1)], ["low data", i.n! < 10 ? "yes" : "no"]] }; } },
  { group: "Certainty", name: "Certain gap", where: ["Insight ranking"], src: "advise/certainty.py certain_gap",
    text: () => "gap = distance from the baseline to the near edge of the interval (0 if it crosses) · score = gap ÷ 0.10",
    inputs: [["w", "wins", 15], ["n", "games", 20], ["b", "baseline", 0.5]],
    run: (i) => { const [lo, hi] = F.wilson(i.w!, i.n!); const g = F.certainGap(lo, hi, i.b!); return { main: (g / 0.1).toFixed(2), lines: [["interval", `${pct(lo)}–${pct(hi)}`], ["certain gap", pct(g, 1)]] }; } },
  { group: "Certainty", name: "Benjamini-Hochberg", where: ["Insights · clear / maybe"], src: "advise/certainty.py bh_reject",
    text: (s) => `sort the page's p-values; card k is "clear" when p₍ₖ₎ ≤ k/m × ${s.insights.fdr_q.toFixed(2)} (the largest such k and every card below it)`,
    inputs: [["p", "this card's p-value", 0.012], ["k", "its rank k", 2], ["m", "cards on the page m", 8]],
    run: (i, s) => { const lim = F.bhThreshold(i.k!, i.m!, s.insights.fdr_q); return { main: i.p! <= lim ? "clear" : "maybe", lines: [["threshold", lim.toFixed(4)]] }; } },
  { group: "Swings", name: "Win after a follow-up", where: ["Swings · leaves"], src: "ml/actions.py trigger_tables",
    text: () => "win after = mean over trigger moments with that follow-up of M1(3 min later; the 0/1 result if the game ended sooner)\nΔ win = mean of [M1(t + 3 min) − M1(t)] over all trigger moments",
    inputs: [["wp", "win at the moment", 0.52], ["d", "change over 3 min", 0.09]],
    run: (i) => ({ main: pct(i.wp! + i.d!, 1), lines: [["this moment's change", pts(i.d!)]] }) },
];
const GROUPS = ["All", "Draft", "Game plan", "Certainty", "Swings"] as const;

/** Searchable formula cards with a calculator each. */
export function FormulaLibrary({ settings }: { settings: Full }) {
  const [q, setQ] = useState("");
  const [group, setGroup] = useState<(typeof GROUPS)[number]>("All");
  const [inputs, setInputs] = useState<Record<string, Inputs>>(() => Object.fromEntries(FORMULAS.map((f) => [f.name, Object.fromEntries(f.inputs.map(([k, , v]) => [k, v]))])));
  const shown = useMemo(() => FORMULAS.filter((f) => (group === "All" || f.group === group) && `${f.name} ${f.where.join(" ")}`.toLowerCase().includes(q.trim().toLowerCase())), [q, group]);
  return (
    <div className="sg-flib">
      <div className="sg-search">
        <input type="search" id="formula-search" placeholder="Search formulas, e.g. start, Wilson, lane" aria-label="Search formulas" value={q} onChange={(e) => setQ(e.target.value)} />
        <div className="sg-chips" role="group" aria-label="Group">
          {GROUPS.map((g) => <button key={g} type="button" aria-pressed={g === group} onClick={() => setGroup(g)}>{g}</button>)}
        </div>
      </div>
      {shown.map((f) => {
        const vals = inputs[f.name]!;
        const r = f.run(vals, settings);
        return (
          <div className="sg-card sg-fcard" key={f.name}>
            <div className="sg-fleft">
              <span className="kicker">{f.group}</span>
              <h3>{f.name}</h3>
              <div className="sg-where">{f.where.map((w) => <span key={w}>{w}</span>)}</div>
              <pre className="sg-f">{f.text(settings)}</pre>
              <span className="sg-src">{f.src}</span>
            </div>
            <div className="sg-calc">
              <span className="kicker">Try it</span>
              {f.inputs.map(([k, label]) => (
                <label className="sg-crow" key={k}><span>{label}</span>
                  <input type="number" step="any" value={vals[k]} onChange={(e) => setInputs({ ...inputs, [f.name]: { ...vals, [k]: Number(e.target.value) } })} /></label>
              ))}
              <div className="sg-out"><b className="num">{r.main}</b>{r.lines.map(([a, b]) => <span key={a}>{a}: <b className="num">{b}</b></span>)}</div>
            </div>
          </div>
        );
      })}
      {shown.length === 0 && <p className="sg-help">No formula matches “{q}”.</p>}
      <p className="sg-note">Each calculator re-does the engine's arithmetic so you can check a number from any screen. Screens always show the engine's own numbers.</p>
    </div>
  );
}
