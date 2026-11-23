import { useState } from "react";
import type { Meta } from "../../services/api";
import { ROLE_LABEL } from "../../lib/format";
import { ChampImg } from "../Icons";
import { Setup, type SetupState } from "../Setup";
import { Icon } from "../ui/Icon";

interface StripProps { meta: Meta; setup: SetupState; onSetup: (s: SetupState) => void }

/** Broadcast-style matchup strip shown on every screen; "Edit lineup" opens the team and comp selects. */
export function MatchupStrip({ meta, setup, onSetup }: StripProps) {
  const [editing, setEditing] = useState(false);
  const name = (id: string) => String(meta.teams.find((t) => String(t.team_id) === id)?.name ?? id);
  const theirSide = setup.side === "blue" ? "red" : "blue";
  const locked = setup.seriesPicks.flat().length;
  const ports = (picks: SetupState["ours"]) => (
    <div className="ports">
      {picks.map((p) => <div className="port" key={p.role}><ChampImg name={p.champion} /><small>{ROLE_LABEL[p.role]}</small></div>)}
    </div>
  );
  return (
    <section className="strip-wrap" aria-label="Matchup">
      <div className="strip">
        <div className="side">
          <div className="tname"><b>{name(setup.ourTeam)}</b><span>{setup.side === "blue" ? "Blue" : "Red"} side · us</span></div>
          {ports(setup.ours)}
        </div>
        <div className="mid">
          <span className="vs">VS</span>
          <span className="pill">Game {setup.gameNumber} · Bo{setup.bestOf}</span>
          <span className="pill gold" title={locked ? setup.seriesPicks.flat().join(", ") : "No champions locked yet"}><Icon name="lock" />{locked} locked</span>
          <button className="pill" type="button" aria-expanded={editing} onClick={() => setEditing(!editing)}><Icon name="edit" />Edit lineup</button>
        </div>
        <div className="side r">
          <div className="tname"><b>{name(setup.theirTeam)}</b><span>{theirSide === "blue" ? "Blue" : "Red"} side · them</span></div>
          {ports(setup.theirs)}
        </div>
      </div>
      {editing && <div className="panel"><Setup meta={meta} value={setup} onChange={onSetup} /></div>}
    </section>
  );
}
