// Build Lab (D-123, approved redesign mock): a champion's build, the counter build pros won with
// against it, and its best and worst partners, side by side. Plus the compact build strip shown
// under every drafted champion. Every number comes from the engine with its n.
import { useEffect, useMemo, useState } from "react";
import { clock, pct } from "../../lib/format";
import { ApiError, api, type ChampionLab, type PickBuild as Build, type Role } from "../../services/api";
import { ItemIcon, Portrait } from "../Icons";
import { N } from "../ui/N";
import { ROLE_NAME } from "../ui/RoleIcon";

export interface LabTarget { champion: string; role: Role; vs: string | null }

const DEBOUNCE_MS = 150;

/** Builds for every drafted champion, keyed `role:champion`; refetched only when the picks change. */
export function useBuilds(picks: { role: string; champion: string }[]): Map<string, Build> {
  const key = picks.filter((p) => p.champion).map((p) => `${p.role}:${p.champion}`).sort().join(",");
  const [map, setMap] = useState<Map<string, Build>>(new Map());
  useEffect(() => {
    if (!key) { setMap(new Map()); return; }
    const ctrl = new AbortController();
    const body = { picks: key.split(",").map((k) => { const [role = "", champion = ""] = k.split(":"); return { role, champion }; }) };
    const timer = window.setTimeout(() => {
      api.builds(body, ctrl.signal)
        .then((r) => setMap(new Map(r.builds.map((b) => [`${b.role}:${b.champion}`, b]))))
        .catch(() => { if (!ctrl.signal.aborted) setMap(new Map()); });
    }, DEBOUNCE_MS);
    return () => { window.clearTimeout(timer); ctrl.abort(); };
  }, [key]);
  return map;
}

/** Core items + boots under a drafted champion, with the first-item time and n. */
export function PickBuild({ build }: { build: Build | undefined }) {
  if (!build) return null;
  if (build.items.length === 0) return <span className="ds-build"><span className="bmeta">No core build with games yet</span></span>;
  return (
    <span className="ds-build" aria-label={`Core build: ${build.items.join(", ")}${build.boots ? `, ${build.boots}` : ""}`}>
      {build.items.map((it) => <ItemIcon key={it} name={it} />)}
      {build.boots && <><span className="plus">+</span><ItemIcon name={build.boots} /></>}
      <span className="bmeta">{build.first_item_s != null ? `1st item ${clock(build.first_item_s)}` : ""}{build.win_rate != null ? ` · won ${pct(build.win_rate)}` : ""} <N n={build.n} lowData={build.low_data} /></span>
    </span>
  );
}

/** The three Build Lab columns for one champion in one role (optionally against our pick). */
export function BuildLab({ champion, role, vs }: LabTarget) {
  const [lab, setLab] = useState<ChampionLab | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    const ctrl = new AbortController();
    setLab(null);
    setError(null);
    api.lab(champion, role, vs, ctrl.signal).then(setLab)
      .catch((e) => { if (!ctrl.signal.aborted) setError(e instanceof ApiError ? e.message : String(e)); });
    return () => ctrl.abort();
  }, [champion, role, vs]);
  const maxLift = useMemo(() => Math.max(1.01, ...(lab?.counter.map((c) => c.lift) ?? [])), [lab]);
  if (error) return <div className="error">{error}</div>;
  if (!lab) return <div className="panel skeleton">Opening the Build Lab…</div>;
  const { core, boots, timings } = lab.build;
  return (
    <div className="lab">
      <section aria-label={`${champion} build`}>
        <div className="lab-h"><h3>{champion}'s build</h3><span className="kicker">{ROLE_NAME[role]}</span></div>
        {core ? (
          <>
            <div className="lab-path">{core.items.map((it, i) => <span key={it} className="lab-path">{i > 0 && <span className="arrow">›</span>}<ItemIcon name={it} /></span>)}</div>
            <span className="lab-note">Most common core path: {pct(core.share)} of games, won {pct(core.win_rate)} <N n={core.n} lowData={core.low_data} /></span>
          </>
        ) : <span className="lab-note">No core path with enough games yet.</span>}
        {boots && <div className="lab-row"><ItemIcon name={boots.item} /><span><b>{boots.item}</b><br /><span className="lab-note">owned by {pct(boots.share)} at 20:00</span></span><N n={boots.n} lowData={boots.low_data} /></div>}
        <span className="kicker">Item timings · pro median</span>
        {timings.map((tm) => (
          <div key={tm.item} className="lab-row"><ItemIcon name={tm.item} /><span>{tm.item}</span>
            <span className="num meta">{tm.p50_s != null ? clock(tm.p50_s) : "–"} <N n={tm.n} lowData={tm.low_data} /></span></div>
        ))}
      </section>
      <section aria-label="Counter build">
        <div className="lab-h"><h3>Counter build</h3><span className="kicker good-c">{vs ? `${vs} into it` : "what beat it"}</span></div>
        {lab.counter.length === 0 && <span className="lab-note">No item cleared the bar (lift 1.03+, enough games) against {champion}{vs ? ` for ${vs}` : ""}.</span>}
        {lab.counter.map((c) => (
          <div key={c.item} className="lab-row">
            <ItemIcon name={c.item} />
            <span><b>{c.item}</b> <N n={c.n} lowData={c.low_data} />{!vs && <><br /><span className="lab-note">pooled over {c.builders} champion{c.builders === 1 ? "" : "s"}</span></>}</span>
            <span className="num good-c">×{c.lift.toFixed(2)}</span>
            <span className="lab-bar"><i style={{ width: `${((c.lift - 1) / (maxLift - 1)) * 100}%` }} /></span>
          </div>
        ))}
        <span className="lab-note">Lift = how much more often the laner facing {champion} won when they built the item (1.10 = 10% more often). What pros did, not proof.</span>
      </section>
      <section aria-label="Synergy">
        <div className="lab-h"><h3>Synergy</h3><span className="kicker">with {champion}</span></div>
        <span className="kicker">Best partners</span>
        {lab.synergy.best.map((p) => <Partner key={`${p.partner}${p.partner_role}`} p={p} good />)}
        {lab.synergy.best.length === 0 && <span className="lab-note">No pairing with games yet.</span>}
        <span className="kicker">Worst partners</span>
        {lab.synergy.worst.map((p) => <Partner key={`${p.partner}${p.partner_role}`} p={p} good={false} />)}
        <span className="lab-note">Win rate when both are on one team, pulled toward {champion}'s own {pct(lab.synergy.best[0]?.prior ?? lab.synergy.worst[0]?.prior ?? null)} as if {lab.k} extra average games.</span>
      </section>
    </div>
  );
}

function Partner({ p, good }: { p: ChampionLab["synergy"]["best"][number]; good: boolean }) {
  return (
    <div className="lab-row">
      <Portrait name={p.partner} side="none" size={32} />
      <span><b>{p.partner}</b> <span className="lab-note">{ROLE_NAME[p.partner_role]}</span> <N n={p.n} lowData={p.low_data} /><br /><span className="lab-note">{p.wins}/{p.n} won</span></span>
      <span className={`num ${good ? "good-c" : "bad-c"}`}>{pct(p.win_rate_shrunk)}</span>
    </div>
  );
}

/** The Build Lab in a side drawer, opened from the draft board, the scout roster or a lane. */
export function BuildLabDrawer({ target, onClose }: { target: LabTarget | null; onClose: () => void }) {
  useEffect(() => {
    if (!target) return;
    const onKey = (e: KeyboardEvent) => { if (e.key === "Escape") onClose(); };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [target, onClose]);
  return (
    <>
      <div className={`drawer-scrim${target ? " on" : ""}`} onClick={onClose} aria-hidden="true" />
      <aside className={`drawer lab-drawer${target ? " on" : ""}`} aria-label="Build Lab" aria-hidden={!target}>
        <div className="drawer-h"><span className="kicker">Build Lab</span><button type="button" className="iconbtn" onClick={onClose}>Close</button></div>
        {target && (
          <>
            <div className="lab-hero"><Portrait name={target.champion} side="them" size={56} />
              <div><h2>{target.champion} · {ROLE_NAME[target.role]}</h2><span className="meta">{target.vs ? `Their build and what beat it, for our ${target.vs}` : "Their build, what beat it, and who it pairs with"}</span></div></div>
            <BuildLab {...target} />
          </>
        )}
      </aside>
    </>
  );
}
