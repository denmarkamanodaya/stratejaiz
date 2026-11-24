// Appearance cards (D-152): theme, motion and the first patch filter, saved in this browser.
import { useState } from "react";
import { loadPrefs, type Motion, type PatchScope, type Prefs, savePrefs, type Theme } from "../../services/prefs";

function Seg<T extends string>({ label, value, options, onChange }: { label: string; value: T; options: [T, string][]; onChange: (v: T) => void }) {
  return (
    <div className="sg-seg" role="group" aria-label={label}>
      {options.map(([k, l]) => <button key={k} type="button" aria-pressed={value === k} onClick={() => onChange(k)}>{l}</button>)}
    </div>
  );
}

/** Three cards; each change applies at once and is saved per browser. */
export function Appearance() {
  const [p, setP] = useState<Prefs>(loadPrefs);
  const set = (next: Partial<Prefs>) => { const v = { ...p, ...next }; setP(v); savePrefs(v); };
  return (
    <div className="sg-grid3">
      <div className="sg-card">
        <h3>Theme</h3>
        <Seg<Theme> label="Theme" value={p.theme} options={[["system", "System"], ["dark", "Dark"], ["light", "Light"]]} onChange={(theme) => set({ theme })} />
        <div className="sg-swatch" aria-hidden="true"><i style={{ background: "var(--bg)" }} /><i style={{ background: "var(--panel)" }} /><i style={{ background: "var(--gold)" }} /><i style={{ background: "var(--us)" }} /><i style={{ background: "var(--them)" }} /></div>
        <span className="sg-help">System follows your OS setting.</span>
      </div>
      <div className="sg-card">
        <h3>Motion</h3>
        <Seg<Motion> label="Motion" value={p.motion} options={[["full", "Full"], ["reduced", "Reduced"]]} onChange={(motion) => set({ motion })} />
        <span className="sg-help">Reduced turns off the curve draw, pin pop-ins and Play the plan glides. Starts on Reduced when your OS asks for less motion.</span>
      </div>
      <div className="sg-card">
        <h3>First patch filter</h3>
        <Seg<PatchScope> label="First patch filter" value={p.patchScope} options={[["all", "All data"], ["latest", "Latest patch"]]} onChange={(patchScope) => set({ patchScope })} />
        <span className="sg-help">What the patch pickers start on (Stratejaiz, Champions, Orgs). Latest patch has fewer games, so more cards carry the low-data flag.</span>
      </div>
    </div>
  );
}
