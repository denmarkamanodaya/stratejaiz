// Fixed rules (D-152): values kept in code on purpose, with why and where.
const RULES: [string, string, string, string][] = [
  ["Low data flag", "n < 10", "Project rule 4: every stat shows n and is flagged under 10, never hidden.", "CLAUDE.md rule 4"],
  ["Lanes count toward the draft", "10+ games", "Matchup games plus form games used must reach 10.", "advise/lane_estimate.py"],
  ["Option shown in the planner", "n ≥ 15, π ≥ 0.05", "Overlap guard for the doubly robust estimate; below it the value is extrapolation.", "planner/options.py · docs/03-models.md"],
  ["Weights clipped", "≤ 20", "Stops one rare move from dominating the estimate.", "docs/08-turnaround.md §4"],
  ["Similar pro moments", "300 at ±60 s", "Neighbourhood size for the options.", "planner/options.py K"],
  ["Option low-data line", "n < 30", "Options flag sooner than cards: their ranges are wider.", "lib/story.ts"],
  ["Interval level", "95% Wilson", "Standard; changing it would change every certain gap.", "advise/certainty.py Z95"],
  ["EB strength clamp", "K 2 – 400", "Keeps the shrink sane when a league's spread is all noise.", "advise/certainty.py"],
  ["Swings window", "3 min after", "Win after and Δ win are measured 3 minutes after the moment.", "ml/actions.py"],
];

/** Read-only table of the fixed rules. */
export function RulesTable() {
  return (
    <div className="sg-card sg-scroll">
      <table className="sg-rules">
        <thead><tr><th>Rule</th><th>Value</th><th>Why fixed</th><th>Source</th></tr></thead>
        <tbody>{RULES.map(([r, v, why, src]) => <tr key={r}><td>{r}</td><td className="v num">{v}</td><td>{why}</td><td className="src">{src}</td></tr>)}</tbody>
      </table>
    </div>
  );
}
