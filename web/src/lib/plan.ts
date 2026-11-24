// Fixed sentence templates for the Game plan (D-110). Every number comes from /v1/match/plan;
// these helpers only choose words (hard rule 3) and never give orders (rule 11).
import type { GamePlan } from "../services/api";
import { clock, pct, ROLE_LABEL } from "./format";

export type Phase = GamePlan["phases"][number];
export type LanePlan = GamePlan["lanes"][number];
export type IfThen = GamePlan["if_then"][number];
export type Conditions = GamePlan["conditions"];
export type Scenario = GamePlan["scenarios"][number];

interface Window { from: number; to: number }

/** A fact with its sample size, for rendering beside an n badge. */
export interface Fact { text: string; n: number | null; lowData: boolean }

const LANE_WORD: Record<string, string> = { top: "top", mid: "mid", bot: "bot", support: "bot" };
const ROLE_WORD: Record<string, string> = { top: "top laner", jungle: "jungler", mid: "mid laner", bot: "bot laner", support: "support" };

export const TRIGGER_LABEL: Record<string, string> = {
  // The data keys on where the kill happened (the lane zone), not who died (audit M11, D-156).
  death_top_before_10: "If we lose a player in top lane before 10:00",
  death_mid_before_10: "If we lose a player in mid lane before 10:00",
  death_bot_before_10: "If we lose a player in bot lane before 10:00",
  kill_top_before_10: "If we get a kill in top lane before 10:00",
  kill_mid_before_10: "If we get a kill in mid lane before 10:00",
  kill_bot_before_10: "If we get a kill in bot lane before 10:00",
  first_dragon_lost: "If we lose first dragon",
  gold_deficit_crossed_1000: "If we fall 1,000 gold behind",
  gold_lead_crossed_1000: "If we get 1,000 gold ahead",
  their_fight_won: "If they win a teamfight",
  their_ace: "If they ace us (5 of ours down)",
};

/** "10, 15–16 min" from spike windows in minutes. */
export const windowText = (ws: readonly Window[]): string =>
  `${ws.map((w) => (w.from === w.to ? `${w.from}` : `${w.from}–${w.to}`)).join(", ")} min`;

/** The phase goal from who reaches more power spikes inside it. */
export function phaseGoal(p: Phase): string {
  const { ours, theirs } = p.windows;
  if (ours.length && !theirs.length) return `Our spike window (${windowText(ours)}): pros play for fights and objectives here.`;
  if (theirs.length && !ours.length) return `They reach more spikes (${windowText(theirs)}): even fights favour them; take what is free.`;
  if (ours.length) return `We spike at ${windowText(ours)}, they spike at ${windowText(theirs)}: fight in ours, give space in theirs.`;
  return "Neither side reaches more spikes here: the options below decide the phase.";
}

/** One line on what the lane estimate means for this player. */
export function laneHeadline(l: LanePlan): string {
  if (!l.counted) return `Not enough games yet (${l.basis_games} of 10): treat as even.`;
  if (l.style === "push") return `Favoured lane (${pct(l.p_lane)}).`;
  if (l.style === "survive") return `Behind on paper (${pct(l.p_lane)}): pros farm safely to their items.`;
  return `Even lane (${pct(l.p_lane)}).`;
}

/** The facts behind a lane row: gank timing, their laner's habits, gold at 15:00. */
export function laneFacts(l: LanePlan): Fact[] {
  const out: Fact[] = [];
  if (l.gank_peak) {
    out.push({ text: `Their jungler's gank risk in ${LANE_WORD[l.role]} lane peaks at ~${clock(l.gank_peak.t)} (${pct(l.gank_peak.p)} of games)`,
      n: l.gank_peak.n, lowData: l.gank_peak.low_data });
  }
  if (l.jungler) {
    out.push({ text: `At ${clock(l.jungler.t)} their jungler is most often in ${l.jungler.label} (${pct(l.jungler.p)})`,
      n: l.jungler.n, lowData: l.jungler.low_data });
  }
  const e = l.their_laner;
  if (e?.first_roam_s != null) out.push({ text: `Their ${ROLE_WORD[l.role]} first roams at ~${clock(e.first_roam_s)}`, n: e.player_n, lowData: e.player_n < 10 });
  if (e?.first_r_s != null) out.push({ text: `${e.champion} usually has ultimate at ~${clock(e.first_r_s)}`, n: e.r_n, lowData: e.r_n < 10 });
  if (l.gd15 != null && l.n > 0) {
    out.push({ text: `Lane gold at 15:00 in this matchup: ${l.gd15 >= 0 ? "+" : ""}${Math.round(l.gd15)}`, n: l.n, lowData: l.n < 10 });
  }
  return out;
}

/** Short role tag for compact rows. */
export const roleTag = (role: string): string => ROLE_LABEL[role] ?? role;
