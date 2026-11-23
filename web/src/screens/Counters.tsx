import { ChampIcon } from "../components/Icons";
import { useEffect, useState } from "react";
import { ApiError, api, type CounterRow, type Meta, type Role } from "../services/api";
import { pct, ROLE_LABEL, ROLES } from "../lib/format";

/** Counter picker: ranked unlocked counters vs one enemy champion, with n and intervals. */
export function CountersScreen({ meta, locked }: { meta: Meta; locked: string[] }) {
  const [role, setRole] = useState<Role>("mid");
  const [enemy, setEnemy] = useState(meta.champions.mid?.[0] ?? "");
  const [rows, setRows] = useState<CounterRow[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!enemy) return;
    const ctrl = new AbortController();
    api.counter({ role, enemy, locked, side: "blue" }, ctrl.signal)
      .then((r) => { setRows(r); setError(null); })
      .catch((e) => { if (!ctrl.signal.aborted) setError(e instanceof ApiError ? e.message : String(e)); });
    return () => ctrl.abort();
  }, [role, enemy, locked]);

  return (
    <section className="panel">
      <div className="row">
        <h2>Counter picks</h2>
        <div style={{ display: "flex", gap: 8 }}>
          <select aria-label="Role" value={role} onChange={(e) => { const r = e.target.value as Role; setRole(r); setEnemy(meta.champions[r]?.[0] ?? ""); }}>
            {ROLES.map((r) => <option key={r} value={r}>{ROLE_LABEL[r]}</option>)}
          </select>
          <select aria-label="Enemy champion" value={enemy} onChange={(e) => setEnemy(e.target.value)}>
            {(meta.champions[role] ?? []).map((c) => <option key={c} value={c}>{c}</option>)}
          </select>
        </div>
      </div>
      {locked.length > 0 && <p className="meta">Fearless locked (excluded): {locked.join(", ")}</p>}
      {error && <div className="error">{error}</div>}
      {!rows && !error && <div className="skeleton">Loading…</div>}
      {rows && (
        <table>
          <thead><tr><th>Champion</th><th>Lane win (blue side)</th><th>80% interval</th><th>GD@15</th><th>n</th><th>Core path</th></tr></thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.champion}>
                <td className="who"><ChampIcon name={r.champion} size={24} />{r.champion}</td><td className="num">{pct(r.p_win, 1)}</td>
                <td className="num">{r.ci80 ? `${pct(r.ci80[0])}–${pct(r.ci80[1])}` : "n/a"}</td>
                <td className="num">{r.gd15 == null ? "n/a" : Math.round(r.gd15)}</td>
                <td className="num">{r.n}{r.low_data && <> <span className="chip low">low data</span></>}</td>
                <td className="meta">{r.core_path ?? "n/a"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      <p className="meta">What pros did and how often it worked; lane win includes side advantage. Pairs with fewer than 10 games are flagged.</p>
    </section>
  );
}
