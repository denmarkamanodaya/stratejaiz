// Champions (D-143): every champion in the pro games as one ranked list in the Stratejaiz layout.
// Pick, ban, presence and win rates with n; filter by role and patch; a row opens a drawer with the
// Build Lab and the champion card (counters, strong into, teams that pick it).
import { useEffect, useMemo, useRef, useState } from "react";
import { ChampionCard } from "../components/ChampionCard";
import { Portrait } from "../components/Icons";
import { BuildLab } from "../components/match/BuildLab";
import { Icon } from "../components/ui/Icon";
import { N } from "../components/ui/N";
import { RoleIcon, ROLE_NAME } from "../components/ui/RoleIcon";
import { pct, ROLES } from "../lib/format";
import { newestFirst } from "../lib/patches";
import { loadPrefs } from "../services/prefs";
import { ApiError, api, type ChampionRow, type ChampionStats, type Meta, type Role } from "../services/api";

type SortKey = "picks" | "bans" | "presence" | "win_rate";
const SORTS: [SortKey, string][] = [["picks", "Pick"], ["bans", "Ban"], ["presence", "Presence"], ["win_rate", "Win"]];
const FIRST = 30;

interface View { row: ChampionRow; picks: number; pickRate: number }

/** With a role filter, picks and pick rate count only games in that role. */
function viewOf(row: ChampionRow, role: Role | "all", games: number): View {
  const picks = role === "all" ? row.picks : row.role_picks[role] ?? 0;
  return { row, picks, pickRate: games ? picks / games : 0 };
}

const sortValue = (v: View, key: SortKey): number =>
  key === "picks" ? v.picks : key === "bans" ? v.row.bans : key === "presence" ? v.row.presence : v.row.win_rate ?? -1;

/** The ranked champion list with its filters and the detail drawer. */
export function ChampionsScreen({ locked }: { meta: Meta; locked: string[] }) {
  const [patch, setPatch] = useState<string | null>(null);
  const [role, setRole] = useState<Role | "all">("all");
  const [sort, setSort] = useState<SortKey>("picks");
  const [query, setQuery] = useState("");
  const [all, setAll] = useState(false);
  const [open, setOpen] = useState<string | null>(null);
  const [data, setData] = useState<ChampionStats | null>(null);
  const [error, setError] = useState<string | null>(null);
  const lockedSet = useMemo(() => new Set(locked), [locked]);
  const scoped = useRef(false);

  useEffect(() => {
    const ctrl = new AbortController();
    api.champions(patch, ctrl.signal)
      .then((d) => {
        setData(d); setError(null);
        // First patch filter (Settings, D-152): "latest" starts on the newest patch, once.
        if (!scoped.current) { scoped.current = true; if (loadPrefs().patchScope === "latest" && d.patches.length) setPatch(newestFirst(d.patches)[0]!); }
      })
      .catch((e) => { if (!ctrl.signal.aborted) setError(e instanceof ApiError ? e.message : String(e)); });
    return () => ctrl.abort();
  }, [patch]);

  const views = useMemo(() => {
    if (!data) return [];
    const q = query.trim().toLowerCase();
    return data.rows
      .map((r) => viewOf(r, role, data.games))
      .filter((v) => (role === "all" || v.picks > 0) && v.row.champion.toLowerCase().includes(q))
      // Win % lists champions with 10+ games first, so one-game 100% rates don't lead (D-90).
      .sort((a, b) => (sort === "win_rate" ? Number(a.picks < 10) - Number(b.picks < 10) : 0)
        || sortValue(b, sort) - sortValue(a, sort) || b.picks - a.picks);
  }, [data, role, sort, query]);
  const shown = all || query ? views : views.slice(0, FIRST);
  const top = Math.max(0.0001, ...views.map((v) => v.pickRate));
  const sel = open ? views.find((v) => v.row.champion === open) ?? null : null;

  return (
    <div className="v2 ch2">
      <section className="ch2-head">
        <div>
          <span className="kicker">Library</span>
          <h2 className="v2-h2">Champions<span className="v2-scope">{data ? `${data.games.toLocaleString()} games · ${data.patch ? `patch ${data.patch}` : `${data.patches.length} patches`}` : "loading"}</span></h2>
          <p className="v2-lead">How often pros pick, ban and win with each champion. Click one for its builds, counters and the teams that play it.</p>
        </div>
        <div className="ch2-tools">
          <input type="search" id="champ-search" placeholder="Search champions" aria-label="Search champions" value={query} onChange={(e) => setQuery(e.target.value)} />
          <select aria-label="Patch" value={patch ?? ""} onChange={(e) => setPatch(e.target.value || null)}>
            <option value="">All patches</option>
            {data?.patches.map((p) => <option key={p} value={p}>Patch {p}</option>)}
          </select>
        </div>
      </section>

      <div className="ch2-bar">
        <div className="mo-tabs" role="tablist" aria-label="Role">
          {(["all", ...ROLES] as const).map((r) => (
            <button key={r} type="button" role="tab" aria-selected={r === role} onClick={() => setRole(r)}>
              {r === "all" ? "All roles" : <><RoleIcon role={r} size={15} /> {ROLE_NAME[r]}</>}
            </button>
          ))}
        </div>
        <div className="ch2-sort" role="group" aria-label="Sort by">
          <span className="kicker">Sort</span>
          {SORTS.map(([k, label]) => <button key={k} type="button" aria-pressed={k === sort} onClick={() => setSort(k)}>{label}</button>)}
        </div>
      </div>

      {error && <div className="error">{error}</div>}
      {!data && !error && <div className="panel skeleton">Loading champions…</div>}
      {data && (
        <div className="ch2-list" role="table" aria-label="Champions">
          <div className="ch2-row head" role="row">
            <span>#</span><span>Champion</span><span>{role === "all" ? "Pick rate" : `Pick rate as ${ROLE_NAME[role]}`}</span><span>Ban</span><span>Presence</span><span>Win</span><span />
          </div>
          {shown.map((v, i) => {
            const wr = v.row.win_rate;
            const main = v.row.main_role as Role | null;
            return (
              <button key={v.row.champion} type="button" role="row" className={`ch2-row${open === v.row.champion ? " on" : ""}`} onClick={() => setOpen(v.row.champion)}>
                <span className="num ch2-rank">{i + 1}</span>
                <span className="ch2-who">
                  <Portrait name={v.row.champion} side="none" size={38} locked={lockedSet.has(v.row.champion)} />
                  <span><b>{v.row.champion}</b>
                    <small>{main ? <><RoleIcon role={main} size={12} /> {ROLE_NAME[main]}</> : "Banned only"}{lockedSet.has(v.row.champion) && <> · <Icon name="lock" /> locked</>}</small></span>
                </span>
                <span className="ch2-pick"><span className="ch2-meter"><i style={{ width: `${(v.pickRate / top) * 100}%` }} /></span><span className="num">{pct(v.pickRate, 1)}</span></span>
                <span className="num">{pct(v.row.ban_rate, 1)}</span>
                <span className="num">{pct(v.row.presence, 1)}</span>
                <span className="ch2-win"><b className={`num ${wr == null ? "" : wr >= 0.5 ? "up" : "down"}`}>{wr == null ? "–" : pct(wr, 1)}</b><N n={v.picks} lowData={v.picks < 10} /></span>
                <span className="ch2-go">Details ›</span>
              </button>
            );
          })}
          {views.length === 0 && <div className="ch2-empty meta">No champion matches.</div>}
          {!query && views.length > FIRST && (
            <button type="button" className="st-link ch2-more" onClick={() => setAll(!all)}>{all ? `Show the top ${FIRST}` : `Show all ${views.length} champions`}</button>
          )}
        </div>
      )}
      <p className="v2-note">
        Counts from the GRID pro games: one pick is one game. Presence = picked or banned. Win rate is for the games the champion was
        picked, flagged as low data under 10 games. What pros did and how often it worked, not proof of strength.
        {data && ` ${data.rows.length} champions appear in these drafts.`}
      </p>

      <div className={`drawer-scrim${sel ? " on" : ""}`} onClick={() => setOpen(null)} aria-hidden="true" />
      <aside className={`drawer lab-drawer${sel ? " on" : ""}`} aria-label="Champion" aria-hidden={!sel}>
        <div className="drawer-h"><span className="kicker">Champion</span><button type="button" className="iconbtn" onClick={() => setOpen(null)}>Close</button></div>
        {sel && (() => {
          const r = (role !== "all" && sel.row.role_picks[role] ? role : (sel.row.main_role as Role | null)) ?? null;
          return (
            <>
              <div className="lab-hero">
                <Portrait name={sel.row.champion} side="none" size={60} />
                <div><h2>{sel.row.champion}</h2>
                  <span className="meta">{pct(sel.pickRate, 1)} pick · {pct(sel.row.ban_rate, 1)} ban · {sel.row.win_rate == null ? "–" : pct(sel.row.win_rate, 1)} win <N n={sel.picks} lowData={sel.picks < 10} /></span></div>
              </div>
              {r ? <><h3 className="st-h2">Build lab · {ROLE_NAME[r]}</h3><BuildLab champion={sel.row.champion} role={r} vs={null} /></> : <p className="meta">Banned only: no builds.</p>}
              <ChampionCard row={sel.row} patch={patch} locked={locked} hideLocked={false} role={role} />
            </>
          );
        })()}
      </aside>
    </div>
  );
}
