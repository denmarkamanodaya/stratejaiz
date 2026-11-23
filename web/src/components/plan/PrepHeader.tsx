import type { SetupState } from "../Setup";
import type { Meta } from "../../services/api";
import { Portrait } from "../Icons";

interface PrepHeaderProps { meta: Meta; setup: SetupState; editing: boolean; onEdit: () => void }

/** Game plan heading (mock D-110): eyebrow, title, and both teams with their five picks. */
export function PrepHeader({ meta, setup, editing, onEdit }: PrepHeaderProps) {
  const name = (id: string) => String(meta.teams.find((t) => String(t.team_id) === id)?.name ?? id);
  return (
    <div className="gp-head">
      <div className="gp-title">
        <span className="lbl">Prep · Game plan</span>
        <h1>How we win this game</h1>
      </div>
      <div className="gp-match">
        <span className="gp-team us-c">{name(setup.ourTeam)}</span>
        <span className="gp-ports">{setup.ours.map((p) => <Portrait key={p.role} name={p.champion} size={30} />)}</span>
        <span className="lbl">vs</span>
        <span className="gp-ports">{setup.theirs.map((p) => <Portrait key={p.role} name={p.champion} side="them" size={30} />)}</span>
        <span className="gp-team them-c">{name(setup.theirTeam)}</span>
        <button type="button" className="tog" aria-expanded={editing} onClick={onEdit}>{editing ? "Done" : "Edit matchup"}</button>
      </div>
    </div>
  );
}
