import { pct } from "../../lib/format";
import { N } from "./N";

interface TeamRecordProps { wins: number; picks: number; shrunkWr: number; baseWr: number; lowData: boolean }

/**
 * One team's record on a champion: "14/22 wins · 61% vs avg 50% · +11 pts", with n.
 * The shown rate is shrunk toward the champion's average (K = 10 games, D-101), so 5/5 reads ~67%.
 */
export function TeamRecord({ wins, picks, shrunkWr, baseWr, lowData }: TeamRecordProps) {
  const edge = Math.round((shrunkWr - baseWr) * 100);
  return (
    <span className="trec" title={`Raw ${pct(wins / Math.max(1, picks))}; shown rate is pulled toward the champion's ${pct(baseWr)} average`}>
      <span className="num">{wins}/{picks} wins</span>
      <span>{pct(shrunkWr)} vs avg {pct(baseWr)}</span>
      <span className={`edge ${edge > 0 ? "pos" : edge < 0 ? "neg" : ""}`}>{edge > 0 ? "+" : edge < 0 ? "−" : "±"}{Math.abs(edge)} pts</span>
      <N n={picks} lowData={lowData} />
    </span>
  );
}
