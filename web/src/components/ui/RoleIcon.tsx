// Role icons (D-123, approved redesign mock docs/design/redesign-mock.html): original SVGs drawn for
// this project in the same simple geometry players know (top bracket, jungle claw, mid diagonal,
// bot bracket, support figure). Not Riot art.
import { ROLE_LABEL } from "../../lib/format";

const PATHS: Record<string, React.ReactNode> = {
  top: <><path d="M3 3h15l-4 4H7v7l-4 4z" /><rect x="10" y="10" width="5" height="5" opacity=".45" /><path d="M21 6v15H6l3-3h9V9z" opacity=".22" /></>,
  jungle: <><path d="M6 21c-1-6 1-11 6-17-1 5 0 9 2 12-2-1-4 0-5 2l-3 3z" /><path d="M12 21c0-4 2-7 6-10-1 3-1 6 1 8-2-1-4 0-5 1z" opacity=".75" /></>,
  mid: <><path d="M3 17 17 3h4v4L7 21H3z" /><path d="M3 3h9L3 12z" opacity=".22" /><path d="M21 21h-9l9-9z" opacity=".22" /></>,
  bot: <><path d="M21 21H6l4-4h7v-7l4-4z" /><rect x="9" y="9" width="5" height="5" opacity=".45" /><path d="M3 18V3h15l-3 3H6v9z" opacity=".22" /></>,
  support: <><path d="M12 3l3 3-3 3-3-3z" /><path d="M9.5 10h5L13 21h-2z" /><path d="M2 8l7 2-2 3zM22 8l-7 2 2 3z" opacity=".55" /></>,
};

const NAME: Record<string, string> = { top: "Top", jungle: "Jungle", mid: "Mid", bot: "Bot", support: "Support" };

/** One role icon; `dim` greys it (their side). Labelled for screen readers with the role name. */
export function RoleIcon({ role, dim = false, size = 20 }: { role: string; dim?: boolean; size?: number }) {
  return (
    <svg className={`role-ico${dim ? " dim" : ""}`} width={size} height={size} viewBox="0 0 24 24" fill="currentColor"
      role="img" aria-label={NAME[role] ?? ROLE_LABEL[role] ?? role}>
      <title>{NAME[role] ?? role}</title>
      {PATHS[role] ?? null}
    </svg>
  );
}

/** Role icon plus its short name, for filters and tabs. */
export function RoleChip({ role, pressed, onClick, children }: { role: string; pressed?: boolean; onClick?: () => void; children?: React.ReactNode }) {
  return (
    <button type="button" className="rolechip" aria-pressed={pressed} onClick={onClick}>
      <RoleIcon role={role} />{NAME[role] ?? role}{children}
    </button>
  );
}

export const ROLE_NAME = NAME;
