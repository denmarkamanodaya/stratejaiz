import { useState } from "react";
import { Portrait } from "../Icons";
import { ROLE_LABEL, ROLES } from "../../lib/format";
import type { Role } from "../../services/api";

interface ChampionPickerProps {
  title: string;
  champions: string[];
  byRole: Record<string, string[]>;
  locked: Set<string>;
  used: Set<string>;
  role: Role | "all";
  onRole: (r: Role | "all") => void;
  onPick: (champion: string) => void;
  onClear?: () => void;
}

/** Searchable champion grid; Fearless-locked and already-used champions are disabled. */
export function ChampionPicker({ title, champions, byRole, locked, used, role, onRole, onPick, onClear }: ChampionPickerProps) {
  const [q, setQ] = useState("");
  const pool = role === "all" ? champions : (byRole[role] ?? []);
  const shown = pool.filter((c) => c.toLowerCase().includes(q.trim().toLowerCase())).slice().sort();
  return (
    <div className="panel db-picker">
      <div className="ph">
        <h2>{title}</h2>
        <input type="search" id="db-search" placeholder="Search champions" aria-label="Search champions" value={q}
          onChange={(e) => setQ(e.target.value)} />
      </div>
      <div style={{ display: "flex", gap: 8, flexWrap: "wrap", alignItems: "center" }}>
        <div className="seg" role="group" aria-label="Role filter">
          {(["all", ...ROLES] as const).map((r) => (
            <button key={r} type="button" aria-pressed={r === role} onClick={() => onRole(r)}>{r === "all" ? "ALL" : ROLE_LABEL[r]}</button>
          ))}
        </div>
        {onClear && <button type="button" className="iconbtn" onClick={onClear}>Clear slot</button>}
      </div>
      <div className="db-grid" aria-label="Champions; locked ones are disabled">
        {shown.map((c) => {
          const why = locked.has(c) ? " (locked by Fearless)" : used.has(c) ? " (already in this draft)" : "";
          return (
            <button key={c} type="button" className="db-pick" disabled={!!why} title={c + why} onClick={() => onPick(c)}>
              <Portrait name={c} side="none" locked={!!why} />{c}
            </button>
          );
        })}
        {shown.length === 0 && <span className="meta">No champion matches “{q}”.</span>}
      </div>
      <div className="meta">Greyed: locked by Fearless (picked in an earlier game) or already picked/banned in this game.
        {role !== "all" && " Champions listed: 3+ pro games in this role."}</div>
    </div>
  );
}
