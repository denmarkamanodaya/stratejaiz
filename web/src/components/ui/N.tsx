interface NProps { n: number | null | undefined; lowData?: boolean; label?: string }

/**
 * Sample-size badge (hard rule 4). Low data (n < 10, or the engine's own flag) is the dashed amber
 * badge and never hides; the "Show sample sizes" switch hides only the normal badges.
 */
export function N({ n, lowData, label = "n" }: NProps) {
  const value = n ?? 0;
  const low = lowData ?? value < 10;
  return (
    <span className={`n${low ? " low" : ""}`} title={low ? "Low data: few pro games behind this number" : "Sample size"}>
      {low ? "⚠ " : ""}{label} {value}
    </span>
  );
}
