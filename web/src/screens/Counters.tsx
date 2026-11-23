import { useEffect, useState } from "react";
import { ChampImg, Portrait } from "../components/Icons";
import { N } from "../components/ui/N";
import { pct, ROLE_LABEL, ROLES } from "../lib/format";
import { ApiError, api, type CounterRow, type Meta, type Role } from "../services/api";

const QUICK_PICKS = 14; // most-played enemies shown as portraits; the select lists the rest

/** Counter picker: ranked unlocked counters vs one enemy champion, with n; Fearless locks excluded. */
export function CountersScreen({ meta, locked }: { meta: Meta; locked: string[] }) {
  const [role, setRole] = useState<Role>("mid");
  const [enemy, setEnemy] = useState(meta.champions.mid?.[0] ?? "");
  const [rows, setRows] = useState<CounterRow[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const pool = meta.champions[role] ?? [];

  useEffect(() => {
    if (!enemy) return;
    const ctrl = new AbortController();
    setRows(null);
    api.counter({ role, enemy, locked, side: "blue" }, ctrl.signal)
      .then((r) => { setRows(r); setError(null); })
      .catch((e) => { if (!ctrl.signal.aborted) setError(e instanceof ApiError ? e.message : String(e)); });
    return () => ctrl.abort();
  }, [role, enemy, locked]);

  const pickRole = (r: Role) => { setRole(r); setEnemy(meta.champions[r]?.[0] ?? ""); };
  return (
    <section className="panel">
      <div className="ph">
        <h2>Counter picks</h2>
        <div className="seg" role="group" aria-label="Role">
          {ROLES.map((r) => <button key={r} type="button" aria-pressed={r === role} onClick={() => pickRole(r)}>{ROLE_LABEL[r]}</button>)}
        </div>
      </div>
      <div className="lbl" style={{ marginBottom: 8 }}>Enemy champion</div>
      <div className="picker">
        {pool.slice(0, QUICK_PICKS).map((c) => (
          <button key={c} type="button" className="pick" aria-pressed={c === enemy} aria-label={c} title={c} onClick={() => setEnemy(c)}><ChampImg name={c} /></button>
        ))}
        <select aria-label="Any enemy champion" value={enemy} onChange={(e) => setEnemy(e.target.value)}>
          {pool.map((c) => <option key={c} value={c}>{c}</option>)}
        </select>
      </div>
      <div style={{ height: 14 }} />
      <div className="lbl" style={{ marginBottom: 6 }}>Best answers to {enemy}</div>
      {error && <div className="error">{error}</div>}
      {!rows && !error && <div className="skeleton">Loading…</div>}
      {rows && rows.length === 0 && <div className="meta">No unlocked counters with pro games in this role.</div>}
      {rows && rows.map((r, i) => (
        <div className="ctr" key={r.champion} title={r.ci80 ? `80% interval ${pct(r.ci80[0])}–${pct(r.ci80[1])} · ${r.source}` : r.source}>
          <span className="rank">{i + 1}</span>
          <Portrait name={r.champion} />
          <div style={{ minWidth: 0 }}>
            <b>{r.champion}</b>
            <span className="sub">GD15 {r.gd15 == null ? "n/a" : `${r.gd15 >= 0 ? "+" : "−"}${Math.abs(Math.round(r.gd15))}`} · core {r.core_path ?? "n/a"}</span>
          </div>
          <span className="bar"><span className="tug"><i style={{ width: `${r.p_win * 100}%` }} /></span></span>
          <span className="score"><b className="num">{pct(r.p_win, 1)}</b><N n={r.n} lowData={r.low_data} /></span>
        </div>
      ))}
      <div className="caveat">What pros did and how often it worked. Lane win includes side advantage; pairs with fewer than 10 games are flagged.
        {locked.length > 0 && ` Fearless locked (left out): ${locked.join(", ")}.`}</div>
    </section>
  );
}
