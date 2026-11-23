import { useEffect, useMemo, useState } from "react";
import type { SetupState } from "../components/Setup";
import { BanOptions } from "../components/draft/BanOptions";
import { ChampionPicker } from "../components/draft/ChampionPicker";
import { DraftLegend } from "../components/draft/DraftLegend";
import { DraftTabs } from "../components/draft/DraftTabs";
import { TheirComfort } from "../components/draft/TheirComfort";
import { DraftScope } from "../components/draft/DraftScope";
import { DraftScore } from "../components/draft/DraftScore";
import { Playbook } from "../components/draft/Playbook";
import { DraftSlots } from "../components/draft/DraftSlots";
import { SeriesGrid } from "../components/draft/SeriesGrid";
import { assignRoles, bansOf, emptyDraft, type GameDraft, isComplete, lockedBy, nextEmpty, ORDER, ownerOf,
  picksOf, primaryRole, setRolePick, usedIn } from "../lib/draft";
import { ROLE_LABEL, ROLES } from "../lib/format";
import { ApiError, api, type DraftBoard, type Meta, type Playbook as Book, type Role } from "../services/api";

const DEBOUNCE_MS = 150;

interface DraftBoardProps { meta: Meta; setup: SetupState; onSetup: (s: SetupState) => void; onOpenPrep: () => void }

/** Fearless draft board (approved mock): series locks, live 20-slot draft, pick/ban options, comfort picks. */
export function DraftBoardScreen({ meta, setup, onSetup, onOpenPrep }: DraftBoardProps) {
  const { draft, series } = setup;
  const [selected, setSelected] = useState(() => Math.max(0, nextEmpty(draft)));
  const [filter, setFilter] = useState<Role | "all">("all");
  const [optRole, setOptRole] = useState<Role>("mid");
  const [board, setBoard] = useState<DraftBoard | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [book, setBook] = useState<Book | null>(null);
  const byRole = meta.champions;
  const allChamps = useMemo(() => [...new Set(Object.values(byRole).flat())], [byRole]);
  const name = (id: string) => String(meta.teams.find((t) => String(t.team_id) === id)?.name ?? id);
  const [ourName, theirName] = [name(setup.ourTeam), name(setup.theirTeam)];
  const locked = useMemo(() => new Set(setup.seriesPicks.flat()), [setup.seriesPicks]);
  const used = usedIn(draft);
  const ourPicks = assignRoles(picksOf(draft, "ours"), byRole);
  const theirPicks = assignRoles(picksOf(draft, "theirs"), byRole);

  const setDraft = (d: GameDraft) => onSetup({ ...setup, draft: d });

  useEffect(() => {
    const ctrl = new AbortController();
    const timer = window.setTimeout(() => {
      setLoading(true);
      api.draftBoard({ our_team: setup.ourTeam, their_team: setup.theirTeam, series_picks: setup.seriesPicks,
        game_number: setup.gameNumber, side: draft.ourSide, pick_role: optRole,
        current: { ours: assignRoles(picksOf(draft, "ours"), byRole), theirs: assignRoles(picksOf(draft, "theirs"), byRole),
          bans: bansOf(draft) } }, ctrl.signal)
        .then((b) => { setBoard(b); setError(null); })
        .catch((e) => { if (!ctrl.signal.aborted) setError(e instanceof ApiError ? `${e.code}: ${e.message}` : String(e)); })
        .finally(() => { if (!ctrl.signal.aborted) setLoading(false); });
    }, DEBOUNCE_MS);
    return () => { window.clearTimeout(timer); ctrl.abort(); };
  }, [setup.ourTeam, setup.theirTeam, setup.seriesPicks, setup.gameNumber, draft, optRole, byRole]);

  const step = ORDER[selected]!;
  const mine = ownerOf(draft, selected) === "ours";

  const pickChampion = (champion: string) => {
    const role = step.kind === "pick" ? (filter !== "all" ? filter : primaryRole(champion, byRole)) : undefined;
    const slots = draft.slots.slice();
    slots[selected] = role ? { champion, role } : { champion };
    const next = { ...draft, slots };
    setDraft(next);
    const after = nextEmpty(next, selected + 1);
    if (after >= 0) setSelected(after);
    const following = ORDER[after];
    if (following?.kind === "pick" && ownerOf(next, after) === "ours") {
      const taken = new Set(assignRoles(picksOf(next, "ours"), byRole).map((p) => p.role));
      const free = ROLES.find((r) => !taken.has(r));
      if (free) setOptRole(free);
    }
  };
  const clearSlot = () => { const slots = draft.slots.slice(); slots[selected] = null; setDraft({ ...draft, slots }); };

  const finishGame = () => {
    const nextSeries = [...series, { ...draft, slots: draft.slots.map((s, i) =>
      s && ORDER[i]!.kind === "pick" ? { champion: s.champion, role: (ownerOf(draft, i) === "ours" ? ourPicks : theirPicks)
        .find((p) => p.champion === s.champion)?.role } : s) }];
    onSetup({ ...setup, series: nextSeries, seriesPicks: nextSeries.map(lockedBy), gameNumber: nextSeries.length + 1,
      draft: emptyDraft(draft.ourSide) });
    setSelected(0);
  };
  const reopenLast = () => {
    const last = series[series.length - 1];
    if (!last) return;
    const rest = series.slice(0, -1);
    onSetup({ ...setup, series: rest, seriesPicks: rest.map(lockedBy), gameNumber: rest.length + 1, draft: last });
  };
  const resetGame = () => { onSetup({ ...setup, draft: emptyDraft(draft.ourSide) }); setSelected(0); };
  const resetSeries = () => {
    onSetup({ ...setup, series: [], seriesPicks: [], gameNumber: 1, draft: emptyDraft(draft.ourSide) });
    setSelected(0);
  };
  const setResult = (g: number, result: GameDraft["result"]) =>
    onSetup({ ...setup, series: series.map((d, i) => (i === g ? { ...d, result } : d)) });
  const sendToPrep = () => {
    onSetup({ ...setup, ours: ourPicks, theirs: theirPicks, side: draft.ourSide });
    onOpenPrep();
  };

  const complete = isComplete(draft);
  const seriesOver = series.length >= setup.bestOf;

  // Step 1 (D-104): nothing else shows until an opponent and patch have been analysed.
  const scope = setup.draftScope;
  const scopePatch = scope && scope.team === setup.theirTeam ? scope.patch : null;
  const scopeCard = (
    <DraftScope meta={meta} analysed={scope !== null}
      current={{ ourTeam: setup.ourTeam, team: setup.theirTeam, side: draft.ourSide, bestOf: setup.bestOf, patch: scopePatch }}
      onAnalyse={(c) => onSetup({ ...setup, ourTeam: c.ourTeam, theirTeam: c.team, side: c.side, bestOf: c.bestOf,
        draft: { ...draft, ourSide: c.side }, draftScope: { team: c.team, patch: c.patch } })} />
  );
  if (!scope) return scopeCard;

  const onSetRole = (who: "ours" | "theirs", role: Role, champion: string | null) =>
    setDraft(setRolePick(draft, who, role, champion, byRole));

  // Quick load (D-108): one champion per role from the team's usage scores, skipping locks and
  // champions already used; "replace" frees that side's own picks first.
  const onLoadLineup = async (who: "ours" | "theirs", replace: boolean): Promise<string> => {
    const team = who === "ours" ? setup.ourTeam : setup.theirTeam;
    const teamName = who === "ours" ? ourName : theirName;
    const current = assignRoles(picksOf(draft, who), byRole);
    const own = new Set(replace ? current.map((p) => p.champion) : []);
    const exclude = [...new Set([...locked, ...used])].filter((c) => !own.has(c));
    try {
      const lineup = await api.lineup(team, who === "theirs" ? scopePatch : null, exclude);
      let next = draft;
      const filled: string[] = [];
      const missing: string[] = [];
      for (const row of lineup.rows) {
        const role = row.role as Role;
        const has = current.some((p) => p.role === role);
        if (has && !replace) continue;
        if (!row.champion) { missing.push(ROLE_LABEL[role] ?? role); continue; }
        next = setRolePick(next, who, role, row.champion, byRole);
        filled.push(ROLE_LABEL[role] ?? role);
      }
      setDraft(next);
      const window = who === "theirs" && scopePatch ? `patch ${scopePatch}` : "all patches";
      return `Loaded ${filled.length} role${filled.length === 1 ? "" : "s"} for ${teamName} (${window})` +
        (missing.length ? `; no champion with enough games for ${missing.join(", ")}` : "") + ".";
    } catch (e) {
      return e instanceof ApiError ? e.message : String(e);
    }
  };

  const boardTab = seriesOver
    ? <section className="panel"><p className="meta">All {setup.bestOf} games of the series are drafted. Reopen the last game to edit it.</p></section>
    : (
      <section className="db-live">
        <div className="panel">
          <div className="ph"><h2>Game {setup.gameNumber} draft</h2><span className="lbl">Pro order · click a slot to fill or change it</span></div>
          <DraftSlots draft={draft} selected={selected} ourName={ourName} theirName={theirName} onSelect={setSelected} />
        </div>
        <ChampionPicker title={`${step.kind === "ban" ? "Ban" : "Pick"} for ${mine ? ourName : theirName} ${step.label}`}
          champions={allChamps} byRole={byRole} locked={locked} used={used} role={filter} onRole={setFilter}
          onPick={pickChampion} onClear={draft.slots[selected] ? clearSlot : undefined} />
      </section>
    );

  return (
    <>
      {scopeCard}
      <Playbook team={setup.theirTeam} patch={scopePatch} onLoaded={setBook} />
      <DraftScore ourTeam={setup.ourTeam} theirTeam={setup.theirTeam} patch={scopePatch} draft={draft}
        seriesPicks={setup.seriesPicks} byRole={byRole}
        pickSuggestions={board && !loading ? board.pick_suggestions : null} pickRole={optRole} onPickRole={setOptRole}
        theirUsual={book?.roles ?? null} theirName={theirName} champions={allChamps} locked={locked} used={used}
        onSetRole={onSetRole} onLoadLineup={onLoadLineup} />
      {board ? <TheirComfort board={board} /> : !error && <div className="panel skeleton">Loading their comfort picks…</div>}
      {error && <div className="error" role="alert">{error}</div>}
      <DraftTabs tabs={[
        { key: "board", label: `Game ${setup.gameNumber} draft`, content: boardTab },
        { key: "series", label: "Fearless series", content: (
          <SeriesGrid series={series} bestOf={setup.bestOf} gameNumber={setup.gameNumber} ourName={ourName} theirName={theirName}
            onResult={setResult} onRemoveLast={reopenLast} />) },
        { key: "bans", label: "Ban options", content: board
          ? <BanOptions bans={board.ban_suggestions} game={setup.gameNumber} theirName={theirName} loading={loading} />
          : <div className="panel skeleton">Loading ban options…</div> },
      ]} />
      <section className="panel ph" style={{ marginBottom: 0 }}>
        <span className="meta">{complete ? `Both comps are in. Match Prep opens with them, our ${draft.ourSide} side and ${locked.size} locks.`
          : `Fill all 10 picks to send the draft to Match Prep (${ourPicks.length + theirPicks.length}/10 so far).`}</span>
        <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
          <button className="iconbtn" type="button" disabled={draft.slots.every((s) => !s)} onClick={resetGame}
            title="Empty all 20 slots of this game">Reset game</button>
          <button className="iconbtn" type="button" disabled={series.length === 0 && draft.slots.every((s) => !s)} onClick={resetSeries}
            title="Clear every game of the series and its Fearless locks">Reset series</button>
          <button className="iconbtn" type="button" disabled={!complete || setup.gameNumber >= setup.bestOf + 1} onClick={finishGame}>
            Finish game {setup.gameNumber} (lock its picks)</button>
          <button className="iconbtn primary" type="button" disabled={!complete} onClick={sendToPrep}>Send draft to Match Prep</button>
        </div>
      </section>
      <DraftLegend />
    </>
  );
}
