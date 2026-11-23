/** Legend at the bottom of the Champions screen: what every badge and number means (D-113). */
export function ChampionsLegend() {
  return (
    <section className="panel legend" aria-label="Legend">
      <div className="ph"><h2>Legend</h2><span className="lbl">What the badges and numbers mean</span></div>
      <dl className="legend-grid">
        <div><dt><span className="n">n 17</span></dt>
          <dd>Sample size: how many pro games are behind the number next to it. In the table it counts games the champion was
            picked; next to a lane % it counts games of that exact matchup (e.g. Maokai vs Xin Zhao in the jungle: 17 games).</dd></div>
        <div><dt><span className="n low">⚠ n 6</span></dt>
          <dd>Low data: fewer than 10 games. Still shown, never hidden, but treat it as a hint rather than a pattern.</dd></div>
        <div><dt>Pick % · Ban % · Presence</dt>
          <dd>Share of all games in the window where the champion was picked, banned, or either (presence). With a role filter, Pick % counts only games in that role.</dd></div>
        <div><dt><span className="num win">52.1%</span> / <span className="num loss">47.3%</span></dt>
          <dd>Win %: how often the team that picked it won (green 50% or more, red below).</dd></div>
        <div><dt>TOP 96%</dt>
          <dd>Under the name: the champion's main role and the share of its picks played there.</dd></div>
        <div><dt><span className="seg"><button type="button" aria-pressed="true" tabIndex={-1}>JG <span className="num">412</span></button></span></dt>
          <dd>Role switch in the champion card: the roles it was picked in, with the number of games. Lane matchups use the chosen role.</dd></div>
        <div><dt>Counters to it</dt>
          <dd>Champions that did best in the same lane against it. The % is the counter's lane win chance against it, from the
            lane model trained on pro games (blue side, side advantage included). Use them as picks into it.</dd></div>
        <div><dt>Strong into</dt>
          <dd>The other way round: lane opponents this champion did best against, and its lane win chance against each. Avoid these against it.</dd></div>
        <div><dt><span className="tug" style={{ width: 70, display: "inline-block" }}><i style={{ width: "55%" }} /></span></dt>
          <dd>Lane bar: blue = the left champion's share of the lane win chance, red = the opponent's.</dd></div>
        <div><dt>GD15 +117</dt>
          <dd>Gold difference at 15:00 in that matchup, averaged over its pro games: +117 means the left champion's lane was 117 gold ahead.</dd></div>
        <div><dt>core</dt>
          <dd>The counter's most common first items in that role (its core build path).</dd></div>
        <div><dt><span className="cc-lock">locked</span></dt>
          <dd>Fearless: already picked earlier in this series, so it cannot be picked again. Greyed, or hidden with the checkbox.</dd></div>
        <div><dt><span className="num">14/22 wins</span></dt>
          <dd>Team record on the champion: the team won 14 of the 22 games where it picked it.</dd></div>
        <div><dt>61% vs avg 50%</dt>
          <dd>The team's win rate on it compared with every team's average on the same champion. Small records are pulled toward
            the average, as if the team had also played 10 average games, so 5/5 shows about 67%, not 100%.</dd></div>
        <div><dt><span className="edge pos">+11 pts</span></dt>
          <dd>Points = percentage points: the gap between the team's rate and the average. +11 pts means 61% against an average of
            50%: this team does 11 points better on it than other teams. −5 pts means 5 points worse.</dd></div>
      </dl>
      <div className="caveat">What pros did and how often it worked, not proof of strength.</div>
    </section>
  );
}
