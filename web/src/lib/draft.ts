// Draft rules for the Draft Board (approved mock docs/design/draft-board-mock.html): pro draft
// order, which slots belong to us, picks and bans of a game, and role assignment. Pure.
import type { Pick, PickOption, Role } from "../services/api";
import { pct, ROLE_LABEL, ROLES } from "./format";

export type Side = "blue" | "red";

/** One filled draft slot; `role` is set for picks once known. */
export interface Slot { champion: string; role?: Role }

/** One game's draft: our side, who picks first (D-156: since 2026 side and first pick are
 *  separate choices; missing = blue), the 20 slots in pro order, and the result once played. */
export interface GameDraft { ourSide: Side; firstPick?: Side; slots: (Slot | null)[]; result: "won" | "lost" | null }

interface Step { side: Side; kind: "ban" | "pick"; label: string; phase: string }

const step = (side: Side, kind: "ban" | "pick", label: string, phase: string): Step => ({ side, kind, label, phase });

/** Tournament draft order: bans 1-6, picks 1-6, bans 7-10, picks 7-10. `side` here is the
 *  first-picking team as "blue"; `slotSide` maps it to the real side for each game. */
export const ORDER: readonly Step[] = [
  step("blue", "ban", "B1", "Ban phase 1"), step("red", "ban", "B1", "Ban phase 1"),
  step("blue", "ban", "B2", "Ban phase 1"), step("red", "ban", "B2", "Ban phase 1"),
  step("blue", "ban", "B3", "Ban phase 1"), step("red", "ban", "B3", "Ban phase 1"),
  step("blue", "pick", "P1", "Pick phase 1"), step("red", "pick", "P1", "Pick phase 1"),
  step("red", "pick", "P2", "Pick phase 1"), step("blue", "pick", "P2", "Pick phase 1"),
  step("blue", "pick", "P3", "Pick phase 1"), step("red", "pick", "P3", "Pick phase 1"),
  step("red", "ban", "B4", "Ban phase 2"), step("blue", "ban", "B4", "Ban phase 2"),
  step("red", "ban", "B5", "Ban phase 2"), step("blue", "ban", "B5", "Ban phase 2"),
  step("red", "pick", "P4", "Pick phase 2"), step("blue", "pick", "P4", "Pick phase 2"),
  step("blue", "pick", "P5", "Pick phase 2"), step("red", "pick", "P5", "Pick phase 2"),
];

export const emptyDraft = (ourSide: Side): GameDraft => ({ ourSide, slots: ORDER.map(() => null), result: null });

/** The real side that fills slot `i`, given who picks first. */
export const slotSide = (d: GameDraft, i: number): Side => {
  const first = d.firstPick ?? "blue";
  return ORDER[i]!.side === "blue" ? first : first === "blue" ? "red" : "blue";
};

/** "ours" when slot `i` belongs to our team in this game. */
export const ownerOf = (d: GameDraft, i: number): "ours" | "theirs" => (slotSide(d, i) === d.ourSide ? "ours" : "theirs");

/** Picks of one team, in draft order. */
export const picksOf = (d: GameDraft, who: "ours" | "theirs"): Slot[] =>
  d.slots.flatMap((s, i) => (s && ORDER[i]!.kind === "pick" && ownerOf(d, i) === who ? [s] : []));

/** Bans of one team (or both), in draft order. */
export const bansOf = (d: GameDraft, who?: "ours" | "theirs"): string[] =>
  d.slots.flatMap((s, i) => (s && ORDER[i]!.kind === "ban" && (!who || ownerOf(d, i) === who) ? [s.champion] : []));

/** Every champion picked by either team: these lock for the rest of a hard Fearless series. */
export const lockedBy = (d: GameDraft): string[] => [...picksOf(d, "ours"), ...picksOf(d, "theirs")].map((s) => s.champion);

/** Champions already used in this game (picked or banned). */
export const usedIn = (d: GameDraft): Set<string> => new Set(d.slots.flatMap((s) => (s ? [s.champion] : [])));

/** First empty slot at or after `from`, wrapping; -1 when the draft is full. */
export function nextEmpty(d: GameDraft, from = 0): number {
  for (let k = 0; k < ORDER.length; k++) {
    const i = (from + k) % ORDER.length;
    if (!d.slots[i]) return i;
  }
  return -1;
}

export const isComplete = (d: GameDraft): boolean => picksOf(d, "ours").length === 5 && picksOf(d, "theirs").length === 5;

/** The role a champion is most played in (lowest rank across the per-role lists from /v1/meta). */
export function primaryRole(champion: string, byRole: Record<string, string[]>): Role {
  let best: Role = "mid";
  let bestRank = Infinity;
  for (const role of ROLES) {
    const rank = byRole[role]?.indexOf(champion) ?? -1;
    if (rank >= 0 && rank < bestRank) { best = role; bestRank = rank; }
  }
  return best;
}

/**
 * Gives every pick a distinct role: explicit roles first, then each remaining champion takes the
 * free role where it ranks highest. At most five picks; returned in role order (top to support).
 */
export function assignRoles(slots: Slot[], byRole: Record<string, string[]>): Pick[] {
  const out: Pick[] = [];
  const taken = new Set<Role>();
  for (const s of slots) {
    if (s.role && !taken.has(s.role)) { out.push({ role: s.role, champion: s.champion }); taken.add(s.role); }
  }
  const rest = slots.filter((s) => !out.some((p) => p.champion === s.champion));
  for (const s of rest) {
    const free = ROLES.filter((r) => !taken.has(r));
    const ranked = free.map((r) => ({ r, rank: byRole[r]?.indexOf(s.champion) ?? -1 }))
      .sort((a, b) => (a.rank < 0 ? 1e9 : a.rank) - (b.rank < 0 ? 1e9 : b.rank));
    const role = ranked[0]?.r;
    if (!role) break;
    out.push({ role, champion: s.champion });
    taken.add(role);
  }
  return out.sort((a, b) => ROLES.indexOf(a.role) - ROLES.indexOf(b.role));
}

/**
 * Puts `champion` in `role` for one side, or empties that role when `champion` is null. A pick
 * slot already holding the role is replaced; otherwise the side's first empty pick slot (pro
 * order) is used. Returns the same draft when the side has no empty pick slot left.
 */
export function setRolePick(d: GameDraft, who: "ours" | "theirs", role: Role, champion: string | null, byRole: Record<string, string[]>): GameDraft {
  const resolved = assignRoles(picksOf(d, who), byRole);
  const holder = resolved.find((p) => p.role === role)?.champion;
  const slots = d.slots.slice();
  const index = holder
    ? slots.findIndex((s, i) => s?.champion === holder && ORDER[i]!.kind === "pick" && ownerOf(d, i) === who)
    : slots.findIndex((s, i) => !s && ORDER[i]!.kind === "pick" && ownerOf(d, i) === who);
  if (index < 0) return d;
  slots[index] = champion ? { champion, role } : null;
  return { ...d, slots };
}

/** True when the side can still take a new role (an empty pick slot remains). */
export const hasFreePick = (d: GameDraft, who: "ours" | "theirs"): boolean =>
  d.slots.some((s, i) => !s && ORDER[i]!.kind === "pick" && ownerOf(d, i) === who);

/** The reason line of a pick option: "vs Bard · our SUP: 13 games, 77% WR · our player's pool". */
export function pickReason(o: PickOption): string {
  return [
    o.vs && o.p_win != null ? `vs ${o.vs}` : null,
    o.player_n ? `our ${ROLE_LABEL[o.role]}: ${o.player_n} games, ${pct(o.player_wr ?? 0)} WR` : `not in our ${ROLE_LABEL[o.role]}'s pool`,
    o.source,
  ].filter(Boolean).join(" · ");
}
