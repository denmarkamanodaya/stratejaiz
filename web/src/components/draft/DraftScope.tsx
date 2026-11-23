import { useEffect, useState } from "react";
import { api, type Meta } from "../../services/api";

interface DraftScopeProps {
  meta: Meta;
  team: string;
  scope: { team: string; patch: string | null } | null;
  onAnalyse: (team: string, patch: string | null) => void;
}

/** Step 1 of the Draft screen: choose the opponent and a patch, then Analyse (D-104). */
export function DraftScope({ meta, team, scope, onAnalyse }: DraftScopeProps) {
  const [editing, setEditing] = useState(scope === null);
  const [pickTeam, setPickTeam] = useState(scope?.team ?? team);
  const [patch, setPatch] = useState<string | null>(scope?.patch ?? null);
  const [patches, setPatches] = useState<string[]>([]);
  const teams = [...meta.teams].sort((a, b) => String(a.name).localeCompare(String(b.name)));
  const name = (id: string) => String(meta.teams.find((t) => String(t.team_id) === id)?.name ?? id);

  useEffect(() => {
    const ctrl = new AbortController();
    api.org(pickTeam, null, ctrl.signal).then((o) => setPatches(o.patches)).catch(() => setPatches([]));
    return () => ctrl.abort();
  }, [pickTeam]);

  if (!editing && scope) {
    return (
      <section className="panel scope-line">
        <span className="lbl">Analysing</span>
        <b>{name(scope.team)}</b>
        <span className="meta">{scope.patch ? `patch ${scope.patch}` : "all patches"}</span>
        <button type="button" className="iconbtn" onClick={() => setEditing(true)}>Change</button>
      </section>
    );
  }
  return (
    <section className="panel scope-card">
      <div className="ph"><h2>Start a draft</h2><span className="lbl">Step 1 · opponent and patch</span></div>
      <p className="meta">Choose who you face and which patch to read their habits from. The playbook, draft score and counters
        below all follow this choice.</p>
      <div className="scope-pick">
        <label className="lbl" htmlFor="scope-team">Opponent</label>
        <select id="scope-team" className="org-select" value={pickTeam} onChange={(e) => { setPickTeam(e.target.value); setPatch(null); }}>
          {teams.map((t) => <option key={String(t.team_id)} value={String(t.team_id)}>{String(t.name)}</option>)}
        </select>
        <label className="lbl" htmlFor="scope-patch">Patch</label>
        <select id="scope-patch" value={patch ?? ""} onChange={(e) => setPatch(e.target.value || null)}>
          <option value="">All patches</option>
          {patches.map((p) => <option key={p} value={p}>Patch {p}</option>)}
        </select>
        <button type="button" className="iconbtn primary" onClick={() => { onAnalyse(pickTeam, patch); setEditing(false); }}>Analyse</button>
      </div>
    </section>
  );
}
