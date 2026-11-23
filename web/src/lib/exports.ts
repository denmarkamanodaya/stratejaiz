// Export link parameters, shared by the topline Export buttons. Pure.
import type { SetupState } from "../components/Setup";

/** Query parameters for /v1/export/prep: teams, comps, side, game number and Fearless locks. */
export const prepExportParams = (s: SetupState): Record<string, string> => ({
  our_team: s.ourTeam, their_team: s.theirTeam, side: s.side,
  ours: s.ours.map((p) => `${p.role}:${p.champion}`).join(","),
  theirs: s.theirs.map((p) => `${p.role}:${p.champion}`).join(","),
  game_number: String(s.gameNumber),
  locked: s.seriesPicks.flat().join(","),
});
