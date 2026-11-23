import type { Frame } from "../../services/api";
import { pct } from "../../lib/format";

/** Vertical win-chance bar (horizontal on phones) with a dashed 50% line. */
export function EvalBar({ wp }: { wp: Frame["wp"] | undefined }) {
  const p = wp?.p ?? 0.5;
  const tip = wp?.basis === "similar pro games"
    ? `Share of the ${wp.n} most similar pro games (from your override) that went on to win`
    : "Even game on this side (state model); comp effects are shown per lane";
  return (
    <div className="eval" role="img" aria-label={`Win chance ${pct(p)}`} title={tip}>
      <span className={`evalnum num${p < 0.5 ? " behind" : ""}`}>{wp ? pct(p) : "…"}</span>
      <div className="evalbar"><i style={{ "--p": `${p * 100}%` } as React.CSSProperties} /></div>
      <span className="evalcap">Win<br />chance</span>
    </div>
  );
}
