import { useEffect, useState } from "react";
import { ApiError, api, type ChampionRow, type CounterRow, type Role } from "../services/api";
import { pct, ROLE_LABEL } from "../lib/format";
import { ChampionTeams } from "./ChampionTeams";
import { Portrait } from "./Icons";
import { N } from "./ui/N";

interface ChampionCardProps { row: ChampionRow; patch: string | null; locked: string[]; hideLocked: boolean; role: Role | "all" }

type Rows = CounterRow[] | null;

/** Champion card under a Champions row (D-112, docs/design/champs-counter-mock.html): counters to it,
 *  what it is strong into, and the teams that pick it, for one role. The old Counter screen lives here. */
export function ChampionCard({ row, patch, locked, hideLocked, role: filterRole }: ChampionCardProps) {
  const roles = (Object.entries(row.role_picks) as [Role, number][]).filter(([, n]) => n > 0).sort((a, b) => b[1] - a[1]);
  const start = filterRole !== "all" && row.role_picks[filterRole] ? filterRole : (row.main_role as Role | null) ?? roles[0]?.[0] ?? null;
  const [role, setRole] = useState<Role | null>(start);
  const [counters, setCounters] = useState<Rows>(null);
  const [into, setInto] = useState<Rows>(null);
  const [error, setError] = useState<string | null>(null);
  const champ = row.champion;

  useEffect(() => {
    if (!role) return;
    const ctrl = new AbortController();
    setCounters(null);
    setInto(null);
    setError(null);
    Promise.all([
      api.counter({ role, enemy: champ, locked: hideLocked ? locked : [], side: "blue" }, ctrl.signal),
      api.counterInto({ role, champion: champ, side: "blue" }, ctrl.signal),
    ])
      .then(([c, i]) => { setCounters(c); setInto(i); })
      .catch((e) => { if (!ctrl.signal.aborted) setError(e instanceof ApiError ? e.message : String(e)); });
    return () => ctrl.abort();
  }, [role, champ, hideLocked, locked]);

  return (
    <div className="cc" aria-label={`${champ}: counters, strong into and teams`}>
      <div className="cc-head">
        <div className="cc-name"><Portrait name={champ} side="none" /><div><b>{champ}</b>
          <span className="meta">Lane matchups in the role on the right{locked.length > 0 && !hideLocked ? " · Fearless-locked counters greyed" : ""}</span></div></div>
        {roles.length > 0 && (
          <div className="seg" role="group" aria-label="Role for matchups">
            {roles.map(([r, n]) => <button key={r} type="button" aria-pressed={r === role} onClick={() => setRole(r)}>{ROLE_LABEL[r]} <span className="num">{n}</span></button>)}
          </div>
        )}
      </div>
      {error && <div className="error">{error}</div>}
      <div className="cc-cols">
        {role ? (
          <>
            <LaneList kind="ctr" title={`Counters to ${champ}`} hint="pick these into it" rows={counters} locked={locked}
              foot={`Lane win for the counter vs ${champ} in ${ROLE_LABEL[role]} (blue side, side advantage included).`} />
            <LaneList kind="into" title={`${champ} is strong into`} hint="avoid these vs it" rows={into} locked={[]} champ={champ}
              foot={`Lane win for ${champ} vs each champion in ${ROLE_LABEL[role]}.`} />
          </>
        ) : <div className="cc-col"><span className="meta">Banned only: no picks, so no lane matchups.</span></div>}
        <div className="cc-col teams">
          <div className="ph"><h2>Teams that pick it</h2><span className="meta">wins/games · vs other teams</span></div>
          {row.picks > 0 ? <ChampionTeams champion={champ} patch={patch} /> : <span className="meta">No team picked it in this window.</span>}
        </div>
      </div>
    </div>
  );
}

interface LaneListProps { kind: "ctr" | "into"; title: string; hint: string; rows: Rows; locked: string[]; foot: string; champ?: string }

function LaneList({ kind, title, hint, rows, locked, foot, champ }: LaneListProps) {
  const lockedSet = new Set(locked);
  return (
    <div className={`cc-col ${kind}`}>
      <div className="ph"><h2>{title}</h2><span className="meta">{hint}</span></div>
      {!rows && <span className="skeleton">Loading…</span>}
      {rows && rows.length === 0 && <span className="meta">No champion with pro games in this role.</span>}
      {rows?.map((r, i) => {
        const isLocked = lockedSet.has(r.champion);
        const gd = r.gd15 == null ? "n/a" : `${r.gd15 >= 0 ? "+" : "−"}${Math.abs(Math.round(r.gd15))}`;
        return (
          <div className={`cc-lr${isLocked ? " locked" : ""}`} key={r.champion} title={r.ci80 ? `80% interval ${pct(r.ci80[0])}–${pct(r.ci80[1])} · ${r.source}` : r.source}>
            <span className="rank">{i + 1}</span>
            <Portrait name={r.champion} side={kind === "ctr" ? "us" : "them"} size={36} locked={isLocked} />
            <div style={{ minWidth: 0 }}>
              <b>{r.champion}{isLocked && <span className="cc-lock"> · locked</span>}</b>
              <span className="sub">{kind === "ctr" ? `GD15 ${gd} · core ${r.core_path ?? "n/a"}` : `${champ} GD15 ${gd} vs ${r.champion}`}</span>
            </div>
            <span className="tug"><i style={{ width: `${r.p_win * 100}%` }} /></span>
            <span className="score"><b className="num">{pct(r.p_win, 1)}</b><N n={r.n} lowData={r.low_data} /></span>
          </div>
        );
      })}
      <span className="meta">{foot} Pairs under 10 games are flagged and listed after the supported ones.</span>
    </div>
  );
}
