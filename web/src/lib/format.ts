// Small display helpers (formatting only; every number comes from the engine).
export const clock = (s: number): string => `${Math.floor(s / 60)}:${String(Math.round(s % 60)).padStart(2, "0")}`;
export const pct = (p: number | null | undefined, digits = 0): string =>
  p === null || p === undefined ? "n/a" : `${(p * 100).toFixed(digits)}%`;
export const signedPct = (p: number, digits = 1): string => `${p >= 0 ? "+" : ""}${(p * 100).toFixed(digits)}%`;
/** Gold in thousands, e.g. 1,183 -> "1.2k". */
export const kGold = (g: number | null | undefined): string => (g === null || g === undefined ? "n/a" : `${(g / 1000).toFixed(1)}k`);
export const gold = (g: number | null | undefined): string => (g === null || g === undefined ? "n/a" : `${Math.round(g).toLocaleString()} g`);
export const ROLE_LABEL: Record<string, string> = { top: "TOP", jungle: "JG", mid: "MID", bot: "BOT", support: "SUP" };
export const ROLES = ["top", "jungle", "mid", "bot", "support"] as const;
export const ACTION_LABEL: Record<string, string> = {
  dragon: "Take dragon", baron: "Take Baron", herald: "Take Rift Herald", grubs: "Take void grubs",
  tower_top: "Plates / tower top", tower_mid: "Plates / tower mid", tower_bot: "Plates / tower bot",
  reset_farm: "Reset and farm", skirmish: "Win a skirmish",
};

/** The same moves as their reply (D-140): "they ..." wording for the decision fork. */
export const REPLY_LABEL: Record<string, string> = {
  dragon: "Go for dragon", baron: "Go for Baron", herald: "Take Rift Herald", grubs: "Take void grubs",
  tower_top: "Push top", tower_mid: "Push mid", tower_bot: "Push bot",
  reset_farm: "Reset and farm", skirmish: "Look for a fight",
};
