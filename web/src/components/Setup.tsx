// The match context every screen reads (D-123: set from the Match Bar and the draft).
import type { GameDraft } from "../lib/draft";
import type { Pick } from "../services/api";

export interface SetupState {
  ourTeam: string;
  theirTeam: string;
  side: "blue" | "red";
  gameNumber: number;
  ours: Pick[];
  theirs: Pick[];
  seriesPicks: string[][];
  /** Finished games of the series (Draft Board); `seriesPicks` is derived from them. */
  series: GameDraft[];
  /** The game being drafted now. */
  draft: GameDraft;
  bestOf: 3 | 5;
  /** Org shown on the Orgs screen; separate from the Match Prep opponent (D-103). */
  orgTeam: string;
  /** Opponent and patch the Draft analysis was run for; null until the first "Analyse" (D-104). */
  draftScope: { team: string; patch: string | null } | null;
}
