/** Legend at the bottom of the Draft screen: what every badge and number means (D-107). */
export function DraftLegend() {
  return (
    <section className="panel legend" aria-label="Legend">
      <div className="ph"><h2>Legend</h2><span className="lbl">What the badges and numbers mean</span></div>
      <dl className="legend-grid">
        <div><dt>Counter coverage</dt>
          <dd>Of their picks, how many our own pick is favoured against (lane win at or above the Settings threshold, with a basis).</dd></div>
        <div><dt><span className="n">n 13</span></dt>
          <dd>Sample size: the number of pro games behind the number next to it. Next to a lane % it counts games of that exact
            matchup (e.g. Jax vs Renekton in top: 13 games); next to a team's pick it counts games that team picked it.</dd></div>
        <div><dt><span className="n low">⚠ n 6</span></dt>
          <dd>Low data: fewer than 10 games. Still shown, never hidden, but treat it as a hint rather than a pattern.</dd></div>
        <div><dt><span className="num win">52%</span> / <span className="num loss">47%</span></dt>
          <dd>Lane win chance for our champion against theirs (green 50% or more, red below), from pro games of that matchup.</dd></div>
        <div><dt><span className="src">form + matchup</span> <span className="n">basis 11</span></dt>
          <dd>How a lane % is built: the pro games of that matchup, blended with both players' form on their champions (their
            record on it compared with their own average). Few matchup games → form counts more. "basis" = games used. Hover [i] on the row for the breakdown.</dd></div>
        <div><dt><span className="chip-level low">no basis · 4g</span></dt>
          <dd>Fewer than 10 games of basis (matchup plus form), so the lane is left out of the Draft win chance.</dd></div>
        <div><dt><span className="chip-level low">comfort pick · 15/19 · +16 pts</span></dt>
          <dd>Their team does clearly better on this champion than other teams (10+ games, +10 pts or more): a pick to respect or ban.</dd></div>
        <div><dt><span className="chip-level low">off-role · 1g</span></dt>
          <dd>The champion has fewer than 10 pro games in that role (here: 1 game).</dd></div>
        <div><dt><span className="chip-level high">High · 20g</span> <span className="chip-level medium">Medium</span> <span className="chip-level low">Low</span></dt>
          <dd>Our player's comfort on the pick: High = 10+ games and 50%+ wins, Medium = 3+ games, Low = fewer than 3. "20g" = 20 pro games on it.</dd></div>
        <div><dt><span className="chip-level high">in pool</span></dt>
          <dd>Our player already plays this champion in pro games.</dd></div>
        <div><dt><span className="num">4/7</span></dt>
          <dd>Wins / games: they won 4 of the 7 games where they picked it.</dd></div>
        <div><dt><span className="num">+9 pts</span></dt>
          <dd>How much better this team does on the champion than other pro teams: +9 = about nine percentage points above
            the champion's usual win rate. Small records are pulled toward that average (as if they had also played 10 average games).</dd></div>
        <div><dt><span className="info-btn" aria-hidden="true">i</span></dt>
          <dd>Hover or click for the reason behind a suggestion, e.g. "vs Renekton · our TOP: 16 games, 69% WR · our player's pool".</dd></div>
        <div><dt><span className="usage">score 62</span></dt>
          <dd>Usage score (0–100): how effective a team is with a champion, from its win rate and how often it plays it. The
            formula and its weights live in Settings; it ranks "They usually pick" and the quick-load lineups.</dd></div>
        <div><dt>Likely X</dt>
          <dd>Before they pick a role: their most-played champion there in the chosen patch window.</dd></div>
        <div><dt>Greyed champion</dt>
          <dd>Locked by Fearless (picked earlier in the series) or already picked or banned in this game.</dd></div>
      </dl>
      <div className="caveat">Every number comes from counted pro games in the GRID data. These are options from pro history, not guarantees: the coach decides.</div>
    </section>
  );
}
