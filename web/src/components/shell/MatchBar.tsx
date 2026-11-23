// Match Bar (D-123, approved redesign mock): always on top. Our team and the opponent as
// searchable pickers, swap, side, game of the series, recent matchups, and the page tools.
import { useEffect, useMemo, useRef, useState } from "react";
import type { SetupState } from "../Setup";
import { prepExportParams } from "../../lib/exports";
import { api, type Meta } from "../../services/api";
import { Icon } from "../ui/Icon";

const RECENT_KEY = "stratejaiz.recentMatchups";
const MAX_RECENT = 4;

interface Team { id: string; name: string; games: number }

function readRecent(): [string, string][] {
  try {
    const raw = localStorage.getItem(RECENT_KEY);
    const v = raw ? (JSON.parse(raw) as unknown) : [];
    return Array.isArray(v) ? (v.filter((x) => Array.isArray(x) && x.length === 2) as [string, string][]) : [];
  } catch { return []; }
}
function saveRecent(v: [string, string][]): void {
  try { localStorage.setItem(RECENT_KEY, JSON.stringify(v)); } catch { /* storage unavailable */ }
}

/** Type-to-search team picker: recent teams first, then every team by games played. */
function TeamPicker({ label, side, value, teams, recent, onPick }: {
  label: string; side: "us" | "them"; value: string; teams: Team[]; recent: string[]; onPick: (id: string) => void;
}) {
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState("");
  const [active, setActive] = useState(0);
  const ref = useRef<HTMLDivElement>(null);
  const current = teams.find((t) => t.id === value);
  const q = query.trim().toLowerCase();
  const recentTeams = q ? [] : recent.map((id) => teams.find((t) => t.id === id)).filter((t): t is Team => !!t && t.id !== value);
  const list = teams.filter((t) => t.name.toLowerCase().includes(q));
  const options = [...recentTeams, ...list.filter((t) => !recentTeams.includes(t))];

  useEffect(() => {
    if (!open) return;
    const onDown = (e: MouseEvent) => { if (!ref.current?.contains(e.target as Node)) setOpen(false); };
    window.addEventListener("mousedown", onDown);
    return () => window.removeEventListener("mousedown", onDown);
  }, [open]);

  const choose = (t: Team | undefined) => { if (t) onPick(t.id); setOpen(false); setQuery(""); };
  const onKey = (e: React.KeyboardEvent) => {
    if (e.key === "ArrowDown") { e.preventDefault(); setActive((a) => Math.min(options.length - 1, a + 1)); }
    if (e.key === "ArrowUp") { e.preventDefault(); setActive((a) => Math.max(0, a - 1)); }
    if (e.key === "Enter") { e.preventDefault(); choose(options[active]); }
    if (e.key === "Escape") setOpen(false);
  };
  return (
    <div className={`mb-combo ${side}`} ref={ref}>
      <button type="button" className="mb-team" aria-haspopup="listbox" aria-expanded={open} onClick={() => { setOpen(!open); setActive(0); }}>
        <span><span className="mb-side">{label}</span><b>{current?.name ?? "Pick a team"}</b></span>
        <Icon name="chev" />
      </button>
      {open && (
        <div className="mb-pop">
          <input autoFocus value={query} placeholder="Type a team…" aria-label={`Search ${label.toLowerCase()}`}
            onChange={(e) => { setQuery(e.target.value); setActive(0); }} onKeyDown={onKey} />
          <div role="listbox" aria-label={label} className="mb-list">
            {recentTeams.length > 0 && <span className="mb-group">Recent</span>}
            {options.map((t, i) => (
              <button key={t.id} type="button" role="option" aria-selected={i === active} className="mb-opt"
                onMouseEnter={() => setActive(i)} onClick={() => choose(t)}>
                {t.name}<small>{i < recentTeams.length ? "recent" : `${t.games} games`}</small>
              </button>
            ))}
            {options.length === 0 && <span className="meta" style={{ padding: 8 }}>No team matches “{query}”.</span>}
          </div>
        </div>
      )}
    </div>
  );
}

interface MatchBarProps {
  meta: Meta;
  setup: SetupState;
  onSetup: (s: SetupState) => void;
  onLegend: (() => void) | null;
  showN: boolean;
  onShowN: (v: boolean) => void;
}

/** The one place to change who plays: every screen reads the same match context (D-123). */
export function MatchBar({ meta, setup, onSetup, onLegend, showN, onShowN }: MatchBarProps) {
  const teams = useMemo<Team[]>(() => [...meta.teams]
    .map((t) => ({ id: String(t.team_id), name: String(t.name), games: Number(t.games) }))
    .sort((a, b) => b.games - a.games), [meta.teams]);
  const name = (id: string) => teams.find((t) => t.id === id)?.name ?? id;
  const [recent, setRecent] = useState(readRecent);
  const [exportOpen, setExportOpen] = useState(false);

  // Remember each distinct matchup the coach lands on (per browser).
  useEffect(() => {
    if (!setup.ourTeam || !setup.theirTeam || setup.ourTeam === setup.theirTeam) return;
    setRecent((prev) => {
      const pair: [string, string] = [setup.ourTeam, setup.theirTeam];
      const next = [pair, ...prev.filter(([a, b]) => !(a === pair[0] && b === pair[1]))].slice(0, MAX_RECENT);
      saveRecent(next);
      return next;
    });
  }, [setup.ourTeam, setup.theirTeam]);

  const recentTeams = (exclude: string) => [...new Set(recent.flat())].filter((id) => id !== exclude);
  const setTeams = (ourTeam: string, theirTeam: string) =>
    onSetup({ ...setup, ourTeam, theirTeam, orgTeam: theirTeam, draftScope: setup.draftScope ? { team: theirTeam, patch: null } : null });
  const setSide = (side: "blue" | "red") => onSetup({ ...setup, side, draft: { ...setup.draft, ourSide: side } });
  const toggleTheme = () => {
    const root = document.documentElement;
    const dark = root.dataset.theme ? root.dataset.theme === "dark" : !window.matchMedia("(prefers-color-scheme: light)").matches;
    root.dataset.theme = dark ? "light" : "dark";
  };
  const exports = [
    { label: "Game plan · Markdown", href: api.exportUrl("prep", "md", prepExportParams(setup)), file: "game-plan.md" },
    { label: "Scouting report · Markdown", href: api.exportUrl("scout", "md", { team: setup.theirTeam }), file: "scouting.md" },
    { label: "Scouting report · CSV", href: api.exportUrl("scout", "csv", { team: setup.theirTeam }), file: "scouting.csv" },
    { label: "Draft · Markdown", href: api.exportUrl("draft", "md", { our_team: setup.ourTeam, their_team: setup.theirTeam,
      game_number: String(setup.gameNumber), locked: setup.seriesPicks.flat().join(",") }), file: "draft.md" },
  ];
  const games = Array.from({ length: setup.bestOf }, (_, i) => i + 1);

  return (
    <header className="matchbar" aria-label="Match">
      <TeamPicker label="Our team" side="us" value={setup.ourTeam} teams={teams} recent={recentTeams(setup.theirTeam)}
        onPick={(id) => setTeams(id, id === setup.theirTeam ? setup.ourTeam : setup.theirTeam)} />
      <button type="button" className="mb-swap" aria-label="Swap teams" title="Swap teams"
        onClick={() => setTeams(setup.theirTeam, setup.ourTeam)}>⇄</button>
      <TeamPicker label="Opponent" side="them" value={setup.theirTeam} teams={teams} recent={recentTeams(setup.ourTeam)}
        onPick={(id) => setTeams(id === setup.ourTeam ? setup.theirTeam : setup.ourTeam, id)} />
      <span className="seg" role="group" aria-label="Our side">
        {(["blue", "red"] as const).map((s) => <button key={s} type="button" aria-pressed={setup.side === s} onClick={() => setSide(s)}>{s === "blue" ? "Blue" : "Red"}</button>)}
      </span>
      <span className="seg" role="group" aria-label="Game of the series">
        {games.map((g) => <button key={g} type="button" aria-pressed={setup.gameNumber === g} onClick={() => onSetup({ ...setup, gameNumber: g })}>G{g}</button>)}
      </span>
      <span className="mb-recent">
        {recent.filter(([a, b]) => !(a === setup.ourTeam && b === setup.theirTeam)).slice(0, 3).map(([a, b]) => (
          <button key={`${a}|${b}`} type="button" onClick={() => setTeams(a, b)} title="Switch to this matchup">{name(a)} vs {name(b)}</button>
        ))}
      </span>
      <span className="grow" />
      <span className="mb-tools">
        <label className="switch" htmlFor="showN"><input type="checkbox" id="showN" checked={showN} onChange={(e) => onShowN(e.target.checked)} /> n</label>
        {onLegend && <button className="iconbtn" type="button" onClick={onLegend} aria-haspopup="dialog"><Icon name="help" />Legend</button>}
        <span className="mb-export">
          <button className="iconbtn" type="button" aria-expanded={exportOpen} onClick={() => setExportOpen(!exportOpen)}><Icon name="download" />Export</button>
          {exportOpen && (
            <span className="mb-pop right" role="menu">
              {exports.map((x) => <a key={x.label} role="menuitem" className="mb-opt" href={x.href} download={x.file} onClick={() => setExportOpen(false)}>{x.label}</a>)}
            </span>
          )}
        </span>
        <button className="iconbtn" type="button" onClick={toggleTheme} aria-label="Switch theme"><Icon name="sun" /></button>
      </span>
    </header>
  );
}
