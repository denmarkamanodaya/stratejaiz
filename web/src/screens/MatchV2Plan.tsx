// Game plan page (D-128): opened from Open Match's "Open game plan" button once all 10 picks are
// in. Slides in from the right; a compact header shows both comps and our chance with this draft,
// then the Match room's game plan in plan-only mode.
import { useEffect, useState } from "react";
import type { SetupState } from "../components/Setup";
import { Portrait } from "../components/Icons";
import { InfoTip } from "../components/ui/InfoTip";
import { RoleIcon } from "../components/ui/RoleIcon";
import { assignRoles, isComplete, picksOf } from "../lib/draft";
import { pct, ROLES } from "../lib/format";
import { api, type Meta } from "../services/api";
import { MatchRoomScreen } from "./MatchRoom";

const CHANCE_TIP = "Our estimated chance to win this game with these picks. It starts from the blue or red side win rate, then each lane where both teams have picked adds or takes away its edge. Not the same as their record, which is how often they won in general.";

export function MatchV2PlanScreen({ meta, setup, onSetup }: { meta: Meta; setup: SetupState; onSetup: (s: SetupState) => void }) {
  const draft = setup.draft;
  const done = isComplete(draft);
  const name = (id: string) => String(meta.teams.find((t) => String(t.team_id) === id)?.name ?? id);
  const ours = assignRoles(picksOf(draft, "ours"), meta.champions);
  const theirs = assignRoles(picksOf(draft, "theirs"), meta.champions);
  const patch = setup.draftScope && setup.draftScope.team === setup.theirTeam ? setup.draftScope.patch : null;
  const [chance, setChance] = useState<number | null>(null);

  useEffect(() => {
    if (!done) return;
    const ctrl = new AbortController();
    api.draftScore({ our_team: setup.ourTeam, their_team: setup.theirTeam, side: draft.ourSide, patch,
      series_picks: setup.seriesPicks, ours, theirs }, ctrl.signal)
      .then((s) => setChance(s.overall.win_chance)).catch(() => { if (!ctrl.signal.aborted) setChance(null); });
    return () => ctrl.abort();
  }, [done, JSON.stringify([ours, theirs]), setup.ourTeam, setup.theirTeam, draft.ourSide, patch]);

  if (!done) {
    return (
      <div className="v2 mp">
        <a className="mo-back" href="#match2/open">← Back to draft</a>
        <div className="room-locked"><b>Finish the draft first</b>
          <span className="meta">{picksOf(draft, "ours").length + picksOf(draft, "theirs").length} of 10 picks done. The game plan uses the final picks.</span>
          <a className="mo-plan-btn" href="#match2/open">Go to the draft</a></div>
      </div>
    );
  }
  const comp = (picks: typeof ours, side: "us" | "them") => (
    <span className="mp-comp">
      {ROLES.map((r) => { const c = picks.find((p) => p.role === r)?.champion; return c ? <span key={r} className="mp-pick" title={`${c} · ${r}`}><Portrait name={c} side={side} size={34} /><RoleIcon role={r} size={12} dim={side === "them"} /></span> : null; })}
    </span>
  );
  return (
    <div className="v2 mp">
      <section className="mp-head">
        <div className="mp-l">
          <span className="mo-nav"><a className="mo-scout" href="#match2">← Scouting report</a><a className="mo-scout" href="#match2/open">← Draft</a></span>
          <span className="kicker">Game plan</span>
          <h2 className="v2-h2">{name(setup.ourTeam)} vs {name(setup.theirTeam)}<span className="v2-scope">Game {setup.gameNumber}</span></h2>
          <div className="mp-comps">
            <span className="mp-side us">{name(setup.ourTeam)}</span>{comp(ours, "us")}
            <span className="mp-vs">vs</span>
            {comp(theirs, "them")}<span className="mp-side them">{name(setup.theirTeam)}</span>
          </div>
        </div>
        <div className="mp-chance">
          <span className="kicker">Our chance with this draft <InfoTip label="About our chance with this draft" text={CHANCE_TIP} /></span>
          <b className="num">{chance == null ? "–" : pct(chance, 1)}</b>
        </div>
      </section>
      <MatchRoomScreen meta={meta} setup={setup} onSetup={onSetup} mode="pre" onMode={() => undefined} zone={null} only="plan" />
    </div>
  );
}
