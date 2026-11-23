import { useEffect, useRef, useState } from "react";
import { ROLE_LABEL } from "../../lib/format";
import type { Role } from "../../services/api";
import { Portrait } from "../Icons";
import { InfoTip } from "../ui/InfoTip";
import { N } from "../ui/N";
import { ChampionGrid } from "./ChampionPicker";

/** One suggested champion with its headline number, n and the reason behind it. */
export interface Suggestion { champion: string; metric: string; n: number; lowData: boolean; reason: string; detail?: React.ReactNode }

interface RolePickerProps {
  side: "ours" | "theirs";
  role: Role;
  current: string | null;
  suggestions: Suggestion[] | null;
  canAdd: boolean;
  champions: string[];
  byRole: Record<string, string[]>;
  locked: Set<string>;
  used: Set<string>;
  onPick: (champion: string | null) => void;
  onClose: () => void;
}

/** Popover under a Draft Score row: suggestions first (with [i] reasons), then the full grid (D-106). */
export function RolePicker({ side, role, current, suggestions, canAdd, champions, byRole, locked, used, onPick, onClose }: RolePickerProps) {
  const [filter, setFilter] = useState<Role | "all">(role);
  const ref = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => { if (e.key === "Escape") onClose(); };
    const onDown = (e: MouseEvent) => { if (ref.current && !ref.current.contains(e.target as Node)) onClose(); };
    window.addEventListener("keydown", onKey);
    window.addEventListener("mousedown", onDown);
    return () => { window.removeEventListener("keydown", onKey); window.removeEventListener("mousedown", onDown); };
  }, [onClose]);

  const blocked = (c: string) => locked.has(c) || (used.has(c) && c !== current);
  const usable = (suggestions ?? []).filter((s) => !blocked(s.champion));
  return (
    <div className="role-picker" ref={ref} role="dialog" aria-label={`${side === "ours" ? "Our" : "Their"} ${ROLE_LABEL[role]} pick`}>
      <div className="ph">
        <h2>{side === "ours" ? "Our" : "Their"} {ROLE_LABEL[role]}{current && <span className="status"> · now {current}</span>}</h2>
        <div style={{ display: "flex", gap: 6 }}>
          {current && <button type="button" className="iconbtn" onClick={() => onPick(null)}>Clear</button>}
          <button type="button" className="iconbtn" onClick={onClose} aria-label="Close">Close</button>
        </div>
      </div>
      {!current && !canAdd && <p className="note-warn">All 5 picks are made; change a role that's already filled.</p>}
      {(current || canAdd) && (
        <>
          <span className="lbl">{side === "ours" ? "Suggested for us" : "They usually pick"}</span>
          <div className="rp-suggest">
            {suggestions === null && <span className="skeleton">Loading suggestions…</span>}
            {suggestions !== null && usable.length === 0 && <span className="meta">No unlocked suggestion for this role.</span>}
            {usable.map((s) => (
              <div className="rp-item" key={s.champion}>
                <button type="button" className="rp-choose" onClick={() => onPick(s.champion)}>
                  <Portrait name={s.champion} side={side === "ours" ? "us" : "them"} />
                  <b>{s.champion}</b><span className="num">{s.metric}</span><N n={s.n} lowData={s.lowData} />
                </button>
                {s.detail ? <InfoTip wide label={`Why ${s.champion}`}>{s.detail}</InfoTip> : <InfoTip text={s.reason} label={`Why ${s.champion}`} />}
              </div>
            ))}
          </div>
          <span className="lbl">All champions</span>
          <ChampionGrid champions={champions} byRole={byRole} locked={locked} used={new Set([...used].filter((c) => c !== current))}
            role={filter} onRole={setFilter} onPick={(c) => onPick(c)} />
        </>
      )}
    </div>
  );
}
