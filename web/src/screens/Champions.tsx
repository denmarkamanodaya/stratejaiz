import { useEffect, useMemo, useState } from "react";
import { ChampionCard } from "../components/ChampionCard";
import { Portrait } from "../components/Icons";
import { Icon } from "../components/ui/Icon";
import { N } from "../components/ui/N";
import { RoleIcon, ROLE_NAME } from "../components/ui/RoleIcon";
import { BuildLab } from "../components/match/BuildLab";
import { pct, ROLE_LABEL, ROLES } from "../lib/format";
import { ApiError, api, type ChampionRow, type ChampionStats, type Meta, type Role } from "../services/api";

type SortKey = "picks" | "bans" | "presence" | "win_rate";
const SORTS: [SortKey, string][] = [["picks", "Pick %"], ["bans", "Ban %"], ["presence", "Presence %"], ["win_rate", "Win %"]];

interface View { row: ChampionRow; picks: number; pickRate: number }

/** The view of one row: with a role filter, picks and pick rate count only games in that role. */
function viewOf(row: ChampionRow, role: Role | "all", games: number): View {
  const picks = role === "all" ? row.picks : row.role_picks[role] ?? 0;
  return { row, picks, pickRate: games ? picks / games : 0 };
}

const sortValue = (v: View, key: SortKey): number =>
  key === "picks" ? v.picks : key === "bans" ? v.row.bans : key === "presence" ? v.row.presence : v.row.win_rate ?? -1;

/** Every champion in the pro games: pick, ban, presence and win rates with n; filter by role and patch. */
export function ChampionsScreen({ locked }: { meta: Meta; locked: string[]; onSetOpponent: (team: string) => void }) {
  const [view, setView] = useState<"grid" | "table">("grid");
  const [patch, setPatch] = useState<string | null>(null);
  const [role, setRole] = useState<Role | "all">("all");
  const [sort, setSort] = useState<SortKey>("picks");
  const [query, setQuery] = useState("");
  const [open, setOpen] = useState<string | null>(null);
  const [data, setData] = useState<ChampionStats | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [hideLocked, setHideLocked] = useState(false);
  const lockedSet = useMemo(() => new Set(locked), [locked]);

  useEffect(() => {
    const ctrl = new AbortController();
    api.champions(patch, ctrl.signal)
      .then((d) => { setData(d); setError(null); })
      .catch((e) => { if (!ctrl.signal.aborted) setError(e instanceof ApiError ? e.message : String(e)); });
    return () => ctrl.abort();
  }, [patch]);

  const views = useMemo(() => {
    if (!data) return [];
    const q = query.trim().toLowerCase();
    return data.rows
      .map((r) => viewOf(r, role, data.games))
      .filter((v) => (role === "all" || v.picks > 0) && v.row.champion.toLowerCase().includes(q))
      // Win % lists champions with 10+ games first, so one-game 100% rates don't lead (same rule as Counters, D-90).
      .sort((a, b) => (sort === "win_rate" ? Number(a.picks < 10) - Number(b.picks < 10) : 0)
        || sortValue(b, sort) - sortValue(a, sort) || b.picks - a.picks);
  }, [data, role, sort, query]);
  const top = Math.max(0.0001, ...views.map((v) => v.pickRate));

  return (
    <div className="stack">
    <section className="panel">
      <div className="ph">
        <h2>Champions in pro play</h2>
        <span className="lbl">{data ? `${data.games.toLocaleString()} games · ${data.patch ? `patch ${data.patch}` : `${data.patches.length} patches`}` : "Loading…"}</span>
      </div>
      <div className="champ-filters">
        <div className="seg" role="group" aria-label="Role">
          {(["all", ...ROLES] as const).map((r) => (
            <button key={r} type="button" aria-pressed={r === role} onClick={() => setRole(r)} className="seg-role">{r === "all" ? "All" : <><RoleIcon role={r} size={16} />{ROLE_NAME[r]}</>}</button>
          ))}
        </div>
        <select aria-label="Patch" value={patch ?? ""} onChange={(e) => setPatch(e.target.value || null)}>
          <option value="">All patches</option>
          {data?.patches.map((p) => <option key={p} value={p}>Patch {p}</option>)}
        </select>
        <input type="search" id="champ-search" placeholder="Search champions" aria-label="Search champions" value={query} onChange={(e) => setQuery(e.target.value)} />
        <div className="seg" role="group" aria-label="Sort by">
          {SORTS.map(([k, label]) => <button key={k} type="button" aria-pressed={k === sort} onClick={() => setSort(k)}>{label}</button>)}
        </div>
        <div className="seg" role="group" aria-label="View">
          <button type="button" aria-pressed={view === "grid"} onClick={() => setView("grid")}>Grid</button>
          <button type="button" aria-pressed={view === "table"} onClick={() => setView("table")}>Table</button>
        </div>
        {locked.length > 0 && (
          <label className="switch" htmlFor="hide-locked">
            <input type="checkbox" id="hide-locked" checked={hideLocked} onChange={(e) => setHideLocked(e.target.checked)} /> Hide Fearless-locked counters ({locked.length} locked)
          </label>
        )}
      </div>
      {error && <div className="error">{error}</div>}
      {!data && !error && <div className="skeleton">Loading…</div>}
      {data && view === "grid" && (
        <div className="champ-page">
          {open && (() => {
            const v = views.find((x) => x.row.champion === open);
            if (!v) return null;
            const r = (role !== "all" && v.row.role_picks[role] ? role : (v.row.main_role as Role | null)) ?? null;
            return (
              <section className="panel champ-page" aria-label={`${open} page`}>
                <div className="lab-hero">
                  <Portrait name={open} side="none" size={64} />
                  <div><span className="kicker">Champion</span><h2>{open}</h2>
                    <span className="meta">{pct(v.pickRate, 1)} pick · {pct(v.row.ban_rate, 1)} ban · {v.row.win_rate == null ? "–" : pct(v.row.win_rate, 1)} win <N n={v.picks} lowData={v.picks < 10} /></span></div>
                  <span style={{ flex: 1 }} />
                  <button type="button" className="iconbtn" onClick={() => setOpen(null)}>Close</button>
                </div>
                {r ? <><h3 className="st-h2">Build lab · {open} in {ROLE_NAME[r]}</h3><BuildLab champion={open} role={r} vs={null} /></> : <p className="meta">Banned only: no builds.</p>}
                <ChampionCard row={v.row} patch={patch} locked={locked} hideLocked={hideLocked} role={role} />
              </section>
            );
          })()}
          <div className="champ-grid">
            {views.map((v) => (
              <button key={v.row.champion} type="button" className="champ-tile" aria-pressed={open === v.row.champion}
                onClick={() => { setOpen(open === v.row.champion ? null : v.row.champion); window.scrollTo({ top: 0, behavior: "smooth" }); }}>
                <Portrait name={v.row.champion} side="none" size={52} locked={lockedSet.has(v.row.champion)} />
                <b>{v.row.champion}</b>
                <span className="num meta">{pct(v.pickRate, 1)} pick · <span className={v.row.win_rate == null ? "" : v.row.win_rate >= 0.5 ? "win" : "loss"}>{v.row.win_rate == null ? "–" : pct(v.row.win_rate, 0)}</span></span>
                <N n={v.picks} lowData={v.picks < 10} />
              </button>
            ))}
            {views.length === 0 && <div className="meta">No champion matches.</div>}
          </div>
        </div>
      )}
      {data && view === "table" && (
        <div className="champ-table" role="table" aria-label="Champion statistics">
          <div className="champ-row head" role="row">
            <span role="columnheader">#</span><span role="columnheader" /><span role="columnheader">Champion</span>
            <span role="columnheader">{role === "all" ? "Pick %" : `Pick % as ${ROLE_LABEL[role]}`}</span>
            <span role="columnheader">Ban %</span><span role="columnheader">Presence</span><span role="columnheader">Win %</span><span role="columnheader">Games</span><span role="columnheader" />
          </div>
          {views.map((v, i) => (
            <div key={v.row.champion}>
            <button type="button" className={`champ-row${open === v.row.champion ? " open" : ""}`} role="row" aria-expanded={open === v.row.champion}
              onClick={() => setOpen(open === v.row.champion ? null : v.row.champion)} title="Show counters, what it is strong into and the teams that pick it">
              <span className="rank" role="cell">{i + 1}</span>
              <span role="cell"><Portrait name={v.row.champion} side="none" locked={lockedSet.has(v.row.champion)} /></span>
              <span role="cell" className="champ-name">
                <b>{v.row.champion}</b>
                <span className="sub">{v.row.main_role ? `${ROLE_NAME[v.row.main_role] ?? ROLE_LABEL[v.row.main_role]} ${pct(v.row.role_picks[v.row.main_role]! / Math.max(1, v.row.picks))}` : "Banned only"}
                  {lockedSet.has(v.row.champion) && <> · <Icon name="lock" /> locked</>}</span>
              </span>
              <span role="cell" className="champ-pick">
                <span className="num">{pct(v.pickRate, 1)}</span>
                <span className="meter"><i style={{ width: `${(v.pickRate / top) * 100}%` }} /></span>
              </span>
              <span role="cell" className="num">{pct(v.row.ban_rate, 1)}</span>
              <span role="cell" className="num">{pct(v.row.presence, 1)}</span>
              <span role="cell" className={`num ${v.row.win_rate == null ? "" : v.row.win_rate >= 0.5 ? "win" : "loss"}`}>{v.row.win_rate == null ? "–" : pct(v.row.win_rate, 1)}</span>
              <span role="cell"><N n={v.picks} lowData={v.picks < 10} /></span>
              <span role="cell" className="cc-chip">{open === v.row.champion ? "Close" : "Counters ›"}</span>
            </button>
            {open === v.row.champion && <>
              {v.row.main_role && <div className="cc"><BuildLab champion={v.row.champion} role={(role !== "all" && v.row.role_picks[role] ? role : v.row.main_role) as Role} vs={null} /></div>}
              <ChampionCard row={v.row} patch={patch} locked={locked} hideLocked={hideLocked} role={role} />
            </>}
            </div>
          ))}
          {views.length === 0 && <div className="meta">No champion matches.</div>}
        </div>
      )}
      <div className="caveat">
        Counts from the GRID pro games: one pick is one game. Presence = picked or banned. Win % is for the games the champion was picked
        and is flagged as low data under 10 games. What pros did and how often it worked, not proof of strength. Click a row for its counters, what it is strong into and the teams that pick it (the old Counter screen, D-112).
        {data && ` ${data.rows.length} champions appear in these drafts.`}
      </div>
    </section>
    </div>
  );
}
