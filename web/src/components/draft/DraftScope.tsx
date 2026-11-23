import { useEffect, useState } from "react";
import { api, type Meta } from "../../services/api";

/** Everything step 1 decides: both teams, our side, series length and the patch window. */
export interface ScopeChoice { ourTeam: string; team: string; side: "blue" | "red"; bestOf: 3 | 5; patch: string | null }

interface DraftScopeProps {
  meta: Meta;
  current: ScopeChoice;
  analysed: boolean;
  onAnalyse: (choice: ScopeChoice) => void;
}

/** Step 1 of the Draft screen: choose the opponent and a patch, then Analyse (D-104). */
export function DraftScope({ meta, current, analysed, onAnalyse }: DraftScopeProps) {
  const [editing, setEditing] = useState(!analysed);
  const [choice, setChoice] = useState<ScopeChoice>(current);
  const [patches, setPatches] = useState<string[]>([]);
  const teams = [...meta.teams].sort((a, b) => String(a.name).localeCompare(String(b.name)));
  const name = (id: string) => String(meta.teams.find((t) => String(t.team_id) === id)?.name ?? id);
  const set = (part: Partial<ScopeChoice>) => setChoice({ ...choice, ...part });

  useEffect(() => { if (!editing) setChoice(current); }, [current, editing]);

  useEffect(() => {
    const ctrl = new AbortController();
    api.org(choice.team, null, ctrl.signal).then((o) => setPatches(o.patches)).catch(() => setPatches([]));
    return () => ctrl.abort();
  }, [choice.team]);

  const teamSelect = (id: string, value: string, onPick: (v: string) => void) => (
    <select id={id} className="org-select" value={value} onChange={(e) => onPick(e.target.value)}>
      {teams.map((t) => <option key={String(t.team_id)} value={String(t.team_id)}>{String(t.name)}</option>)}
    </select>
  );

  if (!editing && analysed) {
    return (
      <section className="panel scope-line">
        <span className="lbl">Drafting</span>
        <b>{name(current.ourTeam)}</b><span className="meta">{current.side} side</span>
        <span className="lbl">vs</span>
        <b>{name(current.team)}</b>
        <span className="meta">{current.patch ? `patch ${current.patch}` : "all patches"} · Bo{current.bestOf}</span>
        <button type="button" className="iconbtn" onClick={() => { setChoice(current); setEditing(true); }}>Change</button>
      </section>
    );
  }
  return (
    <section className="panel scope-card">
      <div className="ph"><h2>Start a draft</h2><span className="lbl">Step 1 · teams and patch</span></div>
      <p className="meta">Choose who you face and which patch to read their habits from. The playbook, draft score and counters
        below all follow this choice.</p>
      <div className="scope-pick">
        <label className="lbl" htmlFor="scope-us">Our team</label>
        {teamSelect("scope-us", choice.ourTeam, (v) => set({ ourTeam: v }))}
        <label className="lbl" htmlFor="scope-side">Side</label>
        <select id="scope-side" value={choice.side} onChange={(e) => set({ side: e.target.value as "blue" | "red" })}>
          <option value="blue">Blue</option><option value="red">Red</option>
        </select>
      </div>
      <div className="scope-pick">
        <label className="lbl" htmlFor="scope-team">Opponent</label>
        {teamSelect("scope-team", choice.team, (v) => set({ team: v, patch: null }))}
        <label className="lbl" htmlFor="scope-patch">Patch</label>
        <select id="scope-patch" value={choice.patch ?? ""} onChange={(e) => set({ patch: e.target.value || null })}>
          <option value="">All patches</option>
          {patches.map((p) => <option key={p} value={p}>Patch {p}</option>)}
        </select>
        <label className="lbl" htmlFor="scope-bo">Series</label>
        <select id="scope-bo" value={choice.bestOf} onChange={(e) => set({ bestOf: Number(e.target.value) as 3 | 5 })}>
          <option value={5}>Best of 5</option><option value={3}>Best of 3</option>
        </select>
        <button type="button" className="iconbtn primary" disabled={choice.team === choice.ourTeam}
          onClick={() => { onAnalyse(choice); setEditing(false); }}>Analyse</button>
        {choice.team === choice.ourTeam && <span className="meta">Pick two different teams.</span>}
      </div>
    </section>
  );
}
