import { useEffect, useMemo, useState } from "react";
import { ChampIcon } from "../components/Icons";
import type { SetupState } from "../components/Setup";
import { ChampionPicker } from "../components/draft/ChampionPicker";
import { DraftOptions } from "../components/draft/DraftOptions";
import { DraftSlots } from "../components/draft/DraftSlots";
import { SeriesGrid } from "../components/draft/SeriesGrid";
import { assignRoles, bansOf, emptyDraft, type GameDraft, isComplete, lockedBy, nextEmpty, ORDER, ownerOf,
  picksOf, primaryRole, type Side, usedIn } from "../lib/draft";
import { pct, ROLE_LABEL, ROLES } from "../lib/format";
import { ApiError, api, type DraftBoard, type Meta, type Role } from "../services/api";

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
  const setSide = (side: Side) => onSetup({ ...setup, side, draft: { ...draft, ourSide: side } });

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
  const setResult = (g: number, result: GameDraft["result"]) =>
    onSetup({ ...setup, series: series.map((d, i) => (i === g ? { ...d, result } : d)) });
  const sendToPrep = () => {
    onSetup({ ...setup, ours: ourPicks, theirs: theirPicks, side: draft.ourSide });
    onOpenPrep();
  };

  const complete = isComplete(draft);
  const seriesOver = series.length >= setup.bestOf;
  const enemyKnown = theirPicks.some((p) => p.role === optRole);

  return (
    <>
      <section className="panel db-setup" aria-label="Series setup">
        <label className="db-team"><span className="dot ours" />Our team
          <select value={setup.ourTeam} onChange={(e) => onSetup({ ...setup, ourTeam: e.target.value })}>
            {meta.teams.map((t) => <option key={String(t.team_id)} value={String(t.team_id)}>{String(t.name)}</option>)}
          </select></label>
        <label className="db-team"><span className="dot theirs" />Opponent
          <select value={setup.theirTeam} onChange={(e) => onSetup({ ...setup, theirTeam: e.target.value })}>
            {meta.teams.map((t) => <option key={String(t.team_id)} value={String(t.team_id)}>{String(t.name)}</option>)}
          </select></label>
        <label className="db-team">Series
          <select value={setup.bestOf} onChange={(e) => onSetup({ ...setup, bestOf: Number(e.target.value) as 3 | 5 })}>
            <option value={5}>Best of 5</option><option value={3}>Best of 3</option>
          </select></label>
        <label className="db-team">Side in game {setup.gameNumber}
          <select value={draft.ourSide} onChange={(e) => setSide(e.target.value as Side)}>
            <option value="blue">We are blue</option><option value="red">We are red</option>
          </select></label>
        <span className="meta">Hard Fearless: champions picked in earlier games are locked for both teams.</span>
      </section>
      {error && <div className="error" role="alert">{error}</div>}
      <SeriesGrid series={series} ourName={ourName} theirName={theirName} onResult={setResult} onRemoveLast={reopenLast} />
      {seriesOver ? <section className="panel"><p className="meta">All {setup.bestOf} games of the series are drafted. Reopen the last game to edit it.</p></section> : (
        <section className="db-live">
          <div className="panel">
            <div className="row"><h2>Game {setup.gameNumber} draft</h2><span className="meta">Pro order · click a slot to fill or change it</span></div>
            <DraftSlots draft={draft} selected={selected} ourName={ourName} theirName={theirName} onSelect={setSelected} />
          </div>
          <ChampionPicker title={`${step.kind === "ban" ? "Ban" : "Pick"} for ${mine ? ourName : theirName} ${step.label}`}
            champions={allChamps} byRole={byRole} locked={locked} used={used} role={filter} onRole={setFilter}
            onPick={pickChampion} onClear={draft.slots[selected] ? clearSlot : undefined} />
        </section>
      )}
      {board && !seriesOver && (
        <DraftOptions picks={board.pick_suggestions} bans={board.ban_suggestions} role={optRole} onRole={setOptRole}
          enemyKnown={enemyKnown} game={setup.gameNumber} loading={loading} />
      )}
      {!board && !error && <div className="panel skeleton">Loading draft options…</div>}
      {board && (
        <section className="panel">
          <div className="row"><h2>Their remaining comfort picks</h2><span className="meta">Most-played champions per player, minus locked and used ones</span></div>
          <div className="db-comfort">
            {ROLES.filter((r) => board.their_pools[r]).map((r) => {
              const pool = board.their_pools[r]!;
              return (
                <div className="db-crow" key={r}>
                  <div><span className="meta">{ROLE_LABEL[r]}</span><b>{pool.player}</b></div>
                  <div className="db-ctiles">
                    {pool.comfort.map((c) => (
                      <span className="db-ctile" key={c.champion} title={c.champion}>
                        <ChampIcon name={c.champion} size={36} />{c.champion}
                        <span className="mono">{c.n}g · {pct(c.wr)}</span>{c.low_data && <span className="chip low">low</span>}
                      </span>
                    ))}
                    {pool.comfort.length === 0 && <span className="meta">No unlocked comfort picks left.</span>}
                  </div>
                </div>
              );
            })}
          </div>
        </section>
      )}
      <section className="panel row">
        <span className="meta">{complete ? `Both comps are in. Match Prep opens with them, our ${draft.ourSide} side and ${locked.size} locks.`
          : `Fill all 10 picks to send the draft to Match Prep (${ourPicks.length + theirPicks.length}/10 so far).`}</span>
        <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
          <button className="button" type="button" disabled={!complete || setup.gameNumber >= setup.bestOf + 1} onClick={finishGame}>
            Finish game {setup.gameNumber} (lock its picks)</button>
          <button className="primary" type="button" disabled={!complete} onClick={sendToPrep}>Send draft to Match Prep</button>
        </div>
      </section>
    </>
  );
}
