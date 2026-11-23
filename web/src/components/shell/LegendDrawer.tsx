import { useEffect } from "react";
import type { Screen } from "./Rail";
import { ChampionsLegend } from "../ChampionsLegend";
import { DraftLegend } from "../draft/DraftLegend";
import { PrepLegend } from "../plan/PrepLegend";
import { RoleIcon, ROLE_NAME } from "../ui/RoleIcon";
import { ROLES } from "../../lib/format";

/** Screens that have a legend (D-120): the header's Legend button opens it in a side drawer. */
export const LEGENDS: Partial<Record<Screen, () => React.ReactNode>> = {
  champions: () => <><RoleLegend /><ChampionsLegend /></>,
  match: () => <><RoleLegend /><DraftLegend /><PrepLegend /></>,
  teams: () => <RoleLegend />,
  match2: () => <><RoleLegend /><PrepLegend /></>,
};

/** The five role icons used everywhere a role appears (D-123). */
function RoleLegend() {
  return (
    <section className="lg-roles">
      <h3 className="st-kicker">Roles</h3>
      <div>{ROLES.map((r) => <span key={r} className="lg-role"><RoleIcon role={r} />{ROLE_NAME[r]}</span>)}</div>
    </section>
  );
}

/** Side drawer holding the current screen's legend; Escape or the backdrop closes it. */
export function LegendDrawer({ screen, open, onClose }: { screen: Screen; open: boolean; onClose: () => void }) {
  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => { if (e.key === "Escape") onClose(); };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open, onClose]);
  const content = LEGENDS[screen];
  if (!content) return null;
  return (
    <>
      <div className={`drawer-scrim${open ? " on" : ""}`} onClick={onClose} aria-hidden="true" />
      <aside className={`drawer${open ? " on" : ""}`} aria-label="Legend" aria-hidden={!open}>
        <div className="drawer-h"><h2>Legend</h2><button type="button" className="iconbtn" onClick={onClose}>Close</button></div>
        {open && content()}
      </aside>
    </>
  );
}
