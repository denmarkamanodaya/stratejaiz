import { useEffect, useMemo, useState } from "react";
import { Portrait } from "../components/Icons";
import { N } from "../components/ui/N";
import type { SetupState } from "../components/Setup";
import { ChampionPicker } from "../components/draft/ChampionPicker";
import { DraftOptions } from "../components/draft/DraftOptions";
import { DraftScope } from "../components/draft/DraftScope";
import { DraftScore } from "../components/draft/DraftScore";
import { Playbook } from "../components/draft/Playbook";
import { DraftSlots } from "../components/draft/DraftSlots";
import { SeriesGrid } from "../components/draft/SeriesGrid";
import { assignRoles, bansOf, emptyDraft, type GameDraft, isComplete, lockedBy, nextEmpty, ORDER, ownerOf,
  picksOf, primaryRole, usedIn } from "../lib/draft";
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
  const enemyKnown = theirPicks.some((p) => p.role === optRole);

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

  return (
    <>
      {scopeCard}
      <Playbook team={setup.theirTeam} patch={scopePatch} />
      <DraftScore ourTeam={setup.ourTeam} theirTeam={setup.theirTeam} patch={scopePatch} draft={draft}
        seriesPicks={setup.seriesPicks} byRole={byRole} />
      {error && <div className="error" role="alert">{error}</div>}
      <SeriesGrid series={series} bestOf={setup.bestOf} gameNumber={setup.gameNumber} ourName={ourName} theirName={theirName} onResult={setResult} onRemoveLast={reopenLast} />
      {seriesOver ? <section className="panel"><p className="meta">All {setup.bestOf} games of the series are drafted. Reopen the last game to edit it.</p></section> : (
        <section className="db-live">
          <div className="panel">
            <div className="ph"><h2>Game {setup.gameNumber} draft</h2><span className="lbl">Pro order · click a slot to fill or change it</span></div>
            <DraftSlots draft={draft} selected={selected} ourName={ourName} theirName={theirName} onSelect={setSelected} />
          </div>
          <ChampionPicker title={`${step.kind === "ban" ? "Ban" : "Pick"} for ${mine ? ourName : theirName} ${step.label}`}
            champions={allChamps} byRole={byRole} locked={locked} used={used} role={filter} onRole={setFilter}
            onPick={pickChampion} onClear={draft.slots[selected] ? clearSlot : undefined} />
        </section>
      )}
      {board && !seriesOver && (
        <DraftOptions picks={board.pick_suggestions} bans={board.ban_suggestions} role={optRole} onRole={setOptRole}
          enemyKnown={enemyKnown} game={setup.gameNumber} loading={loading} theirName={theirName} />
      )}
      {!board && !error && <div className="panel skeleton">Loading draft options…</div>}
      {board && (
        <section className="panel">
          <div className="ph"><h2>Their remaining comfort</h2><span className="lbl">Per player, still unlocked and unused</span></div>
          {ROLES.filter((r) => board.their_pools[r]).map((r) => {
            const pool = board.their_pools[r]!;
            return (
              <div className="pool" key={r}>
                <span className="rl">{ROLE_LABEL[r]}<span>{pool.player}</span></span>
                <div className="pp">
                  {pool.comfort.map((c) => (
                    <span className="c" key={c.champion} title={`${c.champion}: ${c.n} games, ${pct(c.wr)} WR`}>
                      <Portrait name={c.champion} side="them" />{c.champion}<span className="n">{c.n}g · {pct(c.wr)}</span>{c.low_data && <N n={c.n} lowData />}
                    </span>
                  ))}
                  {pool.comfort.length === 0 && <span className="meta">No unlocked comfort picks left.</span>}
                </div>
              </div>
            );
          })}
        </section>
      )}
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
    </>
  );
}
