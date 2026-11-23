// Play the plan (D-111): captions, map targets and the momentum series for story beats.
// Fixed templates filled with engine numbers only (hard rule 3); options, not orders (rule 11).
import type { GamePlan } from "../services/api";
import { ACTION_LABEL, clock, pct, signedPct } from "./format";
import { type MapGeometry, pointAtDepth, type Pt } from "./map";
import { OBJ_LABEL, SPIKE_LABEL } from "./markers";
import { type Phase, phaseGoal } from "./plan";

export type Beat = GamePlan["story"][number];
export type Tone = "gold" | "us" | "them" | "fg";

export interface Caption { head: string; text: string; detail: string; n: number | null; lowData: boolean; tone: Tone }

const LOW_OPTION_N = 30;
const act = (a: string | null | undefined) => ACTION_LABEL[a ?? ""] ?? a ?? "";

function replyText(b: Beat): string {
  return b.reply ? ` Their usual reply: ${act(b.reply.reply).toLowerCase()} ${pct(b.reply.p)} (n ${b.reply.n}).` : "";
}

/** The caption card for one beat. */
export function captionOf(b: Beat, phases: readonly Phase[]): Caption {
  const phase = phases.find((p) => p.key === b.phase);
  const base = { n: b.n ?? null, lowData: (b.n ?? 0) < 10 };
  switch (b.kind) {
    case "phase": {
      const best = phase?.options[0];
      return { ...base, tone: "fg", head: `${phase?.name ?? ""} · ${clock(phase?.from_s ?? 0)}–${phase?.key === "late" ? "end" : clock(phase?.to_s ?? 0)}`,
        text: phase ? phaseGoal(phase) : "", detail: best ? `Best option at ${clock(phase!.decision_s)}: ${act(best.action)} (${signedPct(best.dwp)}).` : "",
        n: best?.n ?? null, lowData: (best?.n ?? 0) < LOW_OPTION_N };
    }
    case "decision":
      return { ...base, tone: "gold", lowData: (b.n ?? 0) < LOW_OPTION_N, head: "Decision",
        text: `Best option: ${act(b.action)} (${signedPct(b.dwp ?? 0)} win chance).`,
        detail: `${b.runner_up ? `Runner-up: ${act(b.runner_up.action)} (${signedPct(b.runner_up.dwp)}).` : ""}${replyText(b)} Assumes the take succeeds.` };
    case "line":
      return { ...base, tone: "gold", lowData: (b.n ?? 0) < LOW_OPTION_N, head: "Pros' line",
        text: `Next in the line: ${act(b.action)} (${signedPct(b.dwp ?? 0)} win chance).`, detail: `${replyText(b).trim()} Options, not orders.` };
    case "objective":
      return { ...base, tone: "them", head: "Objective window",
        text: `${OBJ_LABEL[b.objective ?? ""] ?? b.objective} at ~${clock(b.t)}${b.their_first_rate != null ? `: they take it first ${pct(b.their_first_rate)} of games` : ""}.`, detail: "" };
    case "drop":
      return { ...base, tone: "them", head: "Herald drop",
        text: `They usually release Herald ${b.lane === "river" ? "in the river" : b.lane} at ~${clock(b.t)} (${pct(b.p)} of their drops).`, detail: "Expect pressure on that lane's tower right after." };
    case "baron":
      return { ...base, tone: "them", lowData: b.low_data ?? base.lowData, head: "Their Baron",
        text: `Their first Baron usually comes at ~${clock(b.t)}; they take the game's first Baron in ${pct(b.p)} of games.`,
        detail: `With the buff they average ${b.towers?.toFixed(1) ?? "n/a"} towers and end the game ${pct(b.ended)} of the time (${b.barons ?? 0} Barons). Ward the pit before then.` };
    case "gank":
      return { ...base, tone: "them", lowData: b.low_data ?? base.lowData, head: "Gank risk",
        text: `Their jungler's gank risk in ${b.lane} lane peaks at ~${clock(b.t)} (${pct(b.p)} of games).`, detail: "Ward that side of the river before then." };
    case "spike":
      return { n: null, lowData: false, tone: b.team === "ours" ? "us" : "them", head: "Power spike",
        text: `${b.team === "ours" ? "Our" : "Their"} ${b.champion} reaches ${SPIKE_LABEL[b.spike ?? ""] ?? b.spike} at ~${clock(b.t)}.`,
        detail: b.team === "ours" ? "Our side gets stronger here." : "Their side gets stronger here." };
  }
}

/** Where a planner move happens on the map (fixed geography): origin and target, game units. */
export function moveOf(action: string, g: MapGeometry, side: "blue" | "red"): { from: Pt; to: Pt } | null {
  const mid = pointAtDepth(g.lanes.mid, 0.5, side, g.diagonal).p;
  const tower = /^tower_(top|mid|bot)$/.exec(action);
  if (tower) {
    const lane = g.lanes[tower[1] as "top" | "mid" | "bot"];
    return { from: pointAtDepth(lane, 0.4, side, g.diagonal).p, to: pointAtDepth(lane, 0.66, side, g.diagonal).p };
  }
  if (action === "dragon") return { from: mid, to: g.pits.dragon };
  if (action === "baron" || action === "herald" || action === "grubs") return { from: mid, to: g.pits.baron };
  if (action === "reset_farm") return { from: mid, to: g.bases[side] };
  return null;
}

/** Objective pit that pulses for an objective beat. */
export const pitOf = (objective: string | null | undefined): "dragon" | "baron" | null =>
  objective === "dragon" ? "dragon" : objective === "baron" || objective === "herald" || objective === "void_grub" ? "baron" : null;

/** Win chance on the plan: each phase starts at its planner start, then steps at its line's moves. */
export function momentum(phases: readonly Phase[]): { t: number; wp: number }[] {
  const out: { t: number; wp: number }[] = [];
  for (const p of phases) {
    out.push({ t: p.key === "laning" ? 0 : p.decision_s, wp: p.start_wp });
    for (const s of p.line.steps) if (s.t >= p.decision_s && s.t < p.to_s) out.push({ t: s.t, wp: s.wp_after });
  }
  return out;
}
