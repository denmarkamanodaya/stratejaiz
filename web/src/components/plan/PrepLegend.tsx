/** Legend at the bottom of the Game plan: what every badge, colour and number means (D-110). */
export function PrepLegend() {
  return (
    <section className="panel legend" aria-label="Legend">
      <div className="ph"><h2>Legend</h2><span className="lbl">What the badges and numbers mean</span></div>
      <dl className="legend-grid">
        <div><dt><span className="n">n 68</span></dt>
          <dd>Sample size: the number of pro games (or similar pro game states) behind the number next to it.</dd></div>
        <div><dt><span className="n low">⚠ n 6</span></dt>
          <dd>Low data: fewer than 10 games (fewer than 30 similar states for an option). Shown, never hidden; treat it as a hint.</dd></div>
        <div><dt>Draft win chance</dt>
          <dd>Even-game start on this side plus the average lane edge over lanes with 10+ games of basis. Same number as the Draft score.</dd></div>
        <div><dt><span className="num pos">+9.4%</span> / <span className="num neg">−3.1%</span></dt>
          <dd>Δ: change in win chance after that move in similar pro games, assuming the move succeeds. Close numbers mean the choice is open.</dd></div>
        <div><dt>Best option · runner-up</dt>
          <dd>The planner's top-ranked move at the phase's decision clock (6:00, 15:00, 26:00) and the next one. [i] lists every option, the pros' line and their usual reply.</dd></div>
        <div><dt>Spike window</dt>
          <dd>Minutes where one comp reaches more item and level-6 power spikes than the other. Ours = good time to fight; theirs = danger.</dd></div>
        <div><dt><span className="gp-style push">Push</span> <span className="gp-style even">Even</span> <span className="gp-style survive">Survive</span></dt>
          <dd>Lane estimate 53% or more, between, or 47% or less. Lanes with fewer than 10 games of basis always read Even.</dd></div>
        <div><dt><span className="n">basis 34</span></dt>
          <dd>Games used for a lane estimate: matchup games plus both players' form games (D-109).</dd></div>
        <div><dt>Gank risk peak</dt>
          <dd>The clock where their jungler most often ganked that lane before 14:00, and the share of their games it happened in.</dd></div>
        <div><dt>Gold check</dt>
          <dd>Median gold pros on that champion and role had at the end of the phase.</dd></div>
        <div><dt><span className="gp-sit">Situational item</span></dt>
          <dd>An item pros bought more often against this laner or comp (hover for the reason), beyond the core build.</dd></div>
        <div><dt><span className="gp-applied">What-if applied</span></dt>
          <dd>The phase is recomputed from the chosen what-if state; the clock shows where the plan starts.</dd></div>
        <div><dt>If this happens</dt>
          <dd>What pro teams did next after that swing (all teams, not just this opponent) and how the win chance moved on average.</dd></div>
        <div><dt>Map colours</dt>
          <dd>Red glow: where their jungler is usually seen. Amber: where fights end in deaths in this phase. Gold dash: deaths mostly happen past this line. Gold rings: objective pits.</dd></div>
        <div><dt>Play the plan</dt>
          <dd>Play walks the game clock and stops on each story beat (decisions, the pros' line, objective windows, gank risk, power spikes) with a caption. Prev / Next and the beat list jump; space plays, ← → step.</dd></div>
        <div><dt><span className="num" style={{ color: "var(--gold)" }}>━</span> momentum</dt>
          <dd>Gold line above the scrubber: win chance on the plan if each move succeeds (each phase starts from its own planner state). Dashed: even game. Blue / red bands: we / they have reached more power spikes that minute.</dd></div>
        <div><dt>Gold arrow</dt>
          <dd>Where the planned move happens on the map (dragon pit, Baron pit, the lane's tower). Fixed places, not tracked player positions.</dd></div>
        <div><dt><span className="dot" style={{ background: "var(--ward)", display: "inline-block", width: 10, height: 10, borderRadius: 3 }} /> Their wards</dt>
          <dd>Map layer from every control ward the opponent placed (a control ward is used up when placed, so each one is a real position).
            "Where": brighter hexes = more of their wards in the scrubber's phase. "vs league": red where they ward more than the league, blue where less.</dd></div>
        <div><dt>Gap</dt>
          <dd>Hatched blue circle: a spot where the league puts at least 3% of its control wards in this phase and they put less than half of that.
            Room to path or set up unseen. Needs at least 30 of their wards in the phase.</dd></div>
        <div><dt>Favourite spots</dt>
          <dd>1,500-unit areas named by the nearest landmark (from their side: "their raptors" is their jungle), with their share of wards, the league's share and the gap in points.</dd></div>
        <div><dt>Drakes they take</dt>
          <dd>Their share of each dragon element's drakes in their games: 50% is even, 60%+ means they fight for it, 40% or less means they give it up.
            The soul takes the third drake's element and goes to the first team with four drakes; "win % with this soul" is how often that team won.</dd></div>
        <div><dt>Herald drops</dt>
          <dd>Where and when they release Herald (the Eye of the Herald leaving their inventory), by lane, with what follows: a plate or tower in that lane within 90 s.
            The white dots on the map show the places; the Mid phase card and Play show their usual drop.</dd></div>
        <div><dt>Baron buff window</dt>
          <dd>What a team gets in the 3 minutes after Baron: towers, inhibitors, kills, the change in its gold lead, and how often the game ended.
            "When the other team takes it" shows what they lose when defending.</dd></div>
        <div><dt>Teamfight</dt>
          <dd>3+ kills, each within 15 s and about 3,000 units of the previous one. Won = more kills than deaths in it; even fights count for neither side, so the league sits at 50%.
            "After a fight they win": the winner's next tower, dragon, Baron or inhibitor within 60 s, else a reset. Ace = 5 different players of one team die in the fight.</dd></div>
        <div><dt>If they win a teamfight</dt>
          <dd>Red-edged if/then cards come from this opponent's own games: what they did within 60 s of a fight they won or an ace. The other cards are every pro team after that swing, with the average win-chance change.</dd></div>
        <div><dt><span className="info-btn" aria-hidden="true">i</span></dt>
          <dd>Hover or click for the full detail behind a number.</dd></div>
      </dl>
      <div className="caveat">Options, not orders: what pros did in similar games and how often it worked, not proven causes.</div>
    </section>
  );
}
