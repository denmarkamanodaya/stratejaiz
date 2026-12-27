// Draft (D-127, mock docs/design/match-v2-open-mock.html): the step after the scouting report.
// A draft coach walks the ten picks in pro order (our options with the win-chance change, their
// usual picks, how they answer our picks, unusual picks), then the game plan for the final comps.
import { useEffect, useMemo, useState } from "react";
import type { SetupState } from "../components/Setup";
import { Portrait } from "../components/Icons";
import { StartExplain } from "../components/draft/StartExplain";
import { HudGauge } from "../components/ui/HudGauge";
import { BuildLabDrawer, PickBuild, useBuilds, type LabTarget } from "../components/match/BuildLab";
import { Playbook } from "../components/draft/Playbook";
import { RolePicker, type Suggestion } from "../components/draft/RolePicker";
import { BanOptions } from "../components/draft/BanOptions";
import { DraftShift } from "../components/draft/DraftShift";
import { SeriesGrid } from "../components/draft/SeriesGrid";
import { N } from "../components/ui/N";
import { InfoTip } from "../components/ui/InfoTip";
import { RoleIcon, ROLE_NAME } from "../components/ui/RoleIcon";
import { assignRoles, bansOf, lockedBy, ORDER, ownerOf, type GameDraft } from "../lib/draft";
import { pct, ROLES } from "../lib/format";
import { ApiError, api, type DraftBoard, type Meta, type Role, type S } from "../services/api";

type Coach = S["CoachOut"];
type Reply = S["CoachReply"];
type Score = S["DraftScoreOut"];

const DEBOUNCE_MS = 150;
const PICK_SLOTS = ORDER.map((s, i) => (s.kind === "pick" ? i : -1)).filter((i) => i >= 0); // the ten picks in pro order
const LABELS = ["B1", "R1", "R2", "B2", "B3", "R3", "R4", "B4", "B5", "R5"];
const CHANCE_TIP = "Our estimated chance to win this game with these picks. It starts from the side (the win model's chance for an even game on blue or red) adjusted by both teams' records on the sides they play here, each pulled toward the league average by its number of games. Each lane where both teams have picked then adds or takes away its edge.";
const pts = (d: number) => `${d >= 0 ? "+" : "−"}${Math.abs(d * 100).toFixed(1)} pts`;

/** The picks made so far, in pro order, with who made each and its role. */
function sequenceOf(d: GameDraft): { who: "ours" | "theirs"; champion: string; role: Role }[] {
  const out: { who: "ours" | "theirs"; champion: string; role: Role }[] = [];
  for (const i of PICK_SLOTS) {
    const s = d.slots[i];
    if (!s) break;
    out.push({ who: ownerOf(d, i), champion: s.champion, role: (s.role ?? "mid") as Role });
  }
  return out;
}

/** Our side of a lane, in plain words. */
function replyText(r: Reply, enemy: string): React.ReactNode {
  if (r.kind === "holds") return r.p != null
    ? <>Faces our {r.champion}: {r.blended ? "with our player's form, " : ""}we win that lane {pct(r.p)} ({r.n} games)</>
    : <>Faces our {r.champion}: not enough games to tell</>;
  if (r.kind === "answer") return <>Our answer: <b>{r.champion}</b>, wins the lane {pct(r.p)} ({r.n} games)</>;
  return <>No proven answer to {enemy} yet</>;
}

export function StratejaizDraftScreen({ meta, setup, onSetup }: { meta: Meta; setup: SetupState; onSetup: (s: SetupState) => void }) {
  const draft = setup.draft;
  const seq = sequenceOf(draft);
  const [coach, setCoach] = useState<Coach | null>(null);
  const [explain, setExplain] = useState(false);
  const [score, setScore] = useState<Score | null>(null);
  const [board, setBoard] = useState<DraftBoard | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [trail, setTrail] = useState<number[]>([]);
  const [tab, setTab] = useState<"series" | "bans" | "playbook">("playbook");
  const [lab, setLab] = useState<LabTarget | null>(null);
  const [open, setOpen] = useState<{ who: "ours" | "theirs"; role: Role } | null>(null);
  const [patches, setPatches] = useState<string[]>([]);
  useEffect(() => {
    const ctrl = new AbortController();
    api.org(setup.theirTeam, null, ctrl.signal).then((o) => setPatches(o.patches)).catch(() => setPatches([]));
    return () => ctrl.abort();
  }, [setup.theirTeam]);
  const name = (id: string) => String(meta.teams.find((t) => String(t.team_id) === id)?.name ?? id);
  const [ourName, theirName] = [name(setup.ourTeam), name(setup.theirTeam)];
  const patch = setup.draftScope && setup.draftScope.team === setup.theirTeam ? setup.draftScope.patch : null;
  const ours = useMemo(() => assignRoles(seq.filter((p) => p.who === "ours"), meta.champions), [JSON.stringify(seq)]);
  const theirs = useMemo(() => assignRoles(seq.filter((p) => p.who === "theirs"), meta.champions), [JSON.stringify(seq)]);
  const builds = useBuilds([...ours, ...theirs]);
  const allChamps = useMemo(() => {
    const taken = new Set([...seq.map((p) => p.champion), ...setup.seriesPicks.flat()]);
    return [...new Set(Object.values(meta.champions).flat())].filter((c) => !taken.has(c)).sort();
  }, [meta.champions, JSON.stringify(seq), setup.seriesPicks]);
  const key = JSON.stringify({ o: setup.ourTeam, t: setup.theirTeam, s: draft.ourSide, f: draft.firstPick ?? "blue", seq, sp: setup.seriesPicks, patch });

  // Coach + draft score (lane % per role) for the current picks; the win chance joins the trail.
  useEffect(() => {
    const ctrl = new AbortController();
    const timer = window.setTimeout(() => {
      Promise.all([
        api.draftCoach({ our_team: setup.ourTeam, their_team: setup.theirTeam, side: draft.ourSide, first_pick: draft.firstPick ?? "blue", sequence: seq,
          series_picks: setup.seriesPicks, patch }, ctrl.signal),
        api.draftScore({ our_team: setup.ourTeam, their_team: setup.theirTeam, side: draft.ourSide, patch,
          series_picks: setup.seriesPicks, ours, theirs }, ctrl.signal),
      ]).then(([c, s]) => {
        setCoach(c); setScore(s); setError(null);
        setTrail((t) => [...t.slice(0, c.step), c.win_chance]);
      }).catch((e) => { if (!ctrl.signal.aborted) setError(e instanceof ApiError ? `${e.code}: ${e.message}` : String(e)); });
    }, DEBOUNCE_MS);
    return () => { window.clearTimeout(timer); ctrl.abort(); };
  }, [key]);

  // Ban options for the tab (their comfort and threats), from the existing draft board.
  useEffect(() => {
    if (tab !== "bans") return;
    const ctrl = new AbortController();
    api.draftBoard({ our_team: setup.ourTeam, their_team: setup.theirTeam, series_picks: setup.seriesPicks, game_number: setup.gameNumber,
      side: draft.ourSide, pick_role: "mid", current: { ours, theirs, bans: bansOf(draft) } }, ctrl.signal)
      .then(setBoard).catch(() => { if (!ctrl.signal.aborted) setBoard(null); });
    return () => ctrl.abort();
  }, [tab, key]);

  const setDraft = (d: GameDraft) => onSetup({ ...setup, draft: d });
  const pick = (champion: string, role: string) => {
    const i = PICK_SLOTS[seq.length];
    if (i === undefined) return;
    const slots = draft.slots.slice();
    slots[i] = { champion, role: role as Role };
    setDraft({ ...draft, slots });
  };
  const undo = () => {
    const i = PICK_SLOTS[seq.length - 1];
    if (i === undefined) return;
    const slots = draft.slots.slice();
    slots[i] = null;
    setDraft({ ...draft, slots });
  };
  const reset = () => setDraft({ ...draft, slots: draft.slots.map((s, i) => (ORDER[i]!.kind === "pick" ? null : s)) });
  const setSide = (side: "blue" | "red") => onSetup({ ...setup, side, draft: { ...draft, ourSide: side } });
  const finishGame = () => {
    const next = [...setup.series, draft];
    onSetup({ ...setup, series: next, seriesPicks: next.map(lockedBy), gameNumber: next.length + 1,
      draft: { ourSide: draft.ourSide, slots: ORDER.map(() => null), result: null } });
  };

  const wc = coach?.win_chance ?? null;
  const turn = coach?.who ?? null;
  const locked = useMemo(() => new Set(setup.seriesPicks.flat()), [setup.seriesPicks]);
  const used = useMemo(() => new Set(seq.map((p) => p.champion)), [JSON.stringify(seq)]);
  // Suggestions for one cell: what the coach already ranked for that role and side.
  const suggestionsFor = (who: "ours" | "theirs", role: Role): Suggestion[] => {
    if (!coach) return [];
    if (who === "ours") {
      return coach.options.filter((o) => o.role === role).map((o) => ({
        champion: o.champion, metric: pts(o.delta), n: o.n ?? o.games ?? 0, lowData: (o.n ?? o.games ?? 0) < 10,
        reason: o.reason === "beats" ? `Beats their ${o.vs}: wins the lane ${pct(o.p)}` : o.reason === "deny" ? "Their most played champion" : `Our comfort pick: ${o.wins}/${o.games}`,
      }));
    }
    const rows = [
      ...coach.usual.filter((u) => u.role === role).map((u) => ({ champion: u.champion, delta: u.delta, n: u.games, why: `${pct(u.share)} of their games` })),
      ...coach.answers.flatMap((a) => [...a.responses, ...a.pool]).filter((r) => r.role === role)
        .map((r) => ({ champion: r.champion, delta: r.delta ?? null, n: r.n, why: `Answer to our ${seq.find((p) => p.who === "ours")?.champion ?? "pick"}` })),
    ];
    const seen = new Set<string>();
    return rows.filter((r) => (seen.has(r.champion) ? false : (seen.add(r.champion), true))).map((r) => ({
      champion: r.champion, metric: r.delta == null ? "" : pts(r.delta), n: r.n, lowData: r.n < 10, reason: r.why,
    }));
  };
  // A lane only counts once both sides have a pick there: say so when the last pick is still alone.
  const lastPick = seq[seq.length - 1];
  const pendingLane = lastPick && !seq.some((p) => p.who !== lastPick.who && p.role === lastPick.role)
    ? `${lastPick.who === "ours" ? "they" : "we"} pick ${ROLE_NAME[lastPick.role] ?? lastPick.role}` : null;
  const prev = trail.length >= 2 ? trail[trail.length - 2]! : null;
  const done = seq.length >= 10;

  // Trail scale from the data (start and every pick), at least 10 points tall (audit L12).
  const trailVals = [...(coach ? [coach.start_wp] : []), ...trail];
  const tLo = Math.min(...trailVals, 0.5) - 0.02, tHi = Math.max(...trailVals, tLo + 0.12) + 0.02;
  const trailY = (w: number) => 36 - ((w - tLo) / (tHi - tLo)) * 32;
  return (
    <div className="v2 mo">
      <section className="v2-head">
        <div className="v2-headl">
          <a className="mo-scout" href="#stratejaiz">← Scouting report</a>
          <div>
            <span className="kicker">Draft and game plan</span>
            <h2 className="v2-h2">{ourName} vs {theirName}<span className="v2-scope">Game {setup.gameNumber}</span></h2>
            <div className="mo-ctx">
              <span className="seg" role="group" aria-label="Our side">
                {(["blue", "red"] as const).map((s) => <button key={s} type="button" aria-pressed={draft.ourSide === s} onClick={() => setSide(s)}>{s === "blue" ? "Blue" : "Red"}</button>)}
              </span>
              <span className="seg" role="group" aria-label="First pick" title="Who makes the first pick (since 2026 it can be either side)">
                <span className="mo-seg-l">1st pick</span>
                {(["blue", "red"] as const).map((s) => <button key={s} type="button" aria-pressed={(draft.firstPick ?? "blue") === s} onClick={() => setDraft({ ...draft, firstPick: s })}>{s === "blue" ? "Blue" : "Red"}</button>)}
              </span>
              <label className="v2-patch" htmlFor="mo-patch">Patch
                <select id="mo-patch" value={patch ?? ""} onChange={(e) => onSetup({ ...setup, draftScope: { team: setup.theirTeam, patch: e.target.value || null } })}>
                  <option value="">All data</option>
                  {[...patches].sort((a, b) => { const [a1 = 0, a2 = 0] = a.split(".").map(Number); const [b1 = 0, b2 = 0] = b.split(".").map(Number); return b1 - a1 || b2 - a2; })
                    .map((x) => <option key={x} value={x}>{x}</option>)}
                </select>
              </label>
              <span className="seg" role="group" aria-label="Game">
                {Array.from({ length: setup.bestOf }, (_, i) => i + 1).map((g) => <button key={g} type="button" aria-pressed={setup.gameNumber === g} onClick={() => onSetup({ ...setup, gameNumber: g })}>G{g}</button>)}
              </span>
            </div>
          </div>
        </div>
        <div className="v2-score" aria-label="Chance to win the draft">
          <HudGauge value={wc} color="var(--us)">
            <span className="v2-val"><span><b className="num">{wc == null ? "–" : (wc * 100).toFixed(1)}</b><span>{seq.length === 0 ? "% start" : "% our chance"}</span></span></span>
          </HudGauge>
          <div className="v2-parts">
            <span className="kicker">Our chance with this draft <InfoTip label="About our chance with this draft" text={CHANCE_TIP} /></span>
            <span className={`mo-delta${prev != null && wc != null && wc < prev ? " down" : ""}`}>
              {done ? "final · the game plan uses these picks" : prev == null || wc == null ? (coach?.start_coverage && !coach.start_coverage.comparable ? "start · side only" : "start · side and team records") : `${pts(wc - prev)} after ${seq[seq.length - 1]?.champion ?? ""}`}
              {!done && pendingLane ? ` · counts once ${pendingLane}` : ""}
            </span>
            {coach && coach.start_teams && coach.start_teams.length === 2 && (coach.start_coverage?.comparable ?? true) && (
              <span className="mo-start" title="Records on these sides, all patches; each pulled toward the league average">
                {draft.ourSide} side {pct(coach.side_wp ?? 0, 1)} · {coach.start_teams.map((s) => `${s.team} on ${s.side} ${s.wins}/${s.games}${s.low_data ? " (low data)" : ""}`).join(" · ")}
              </span>
            )}
            {coach?.start_coverage && (
              <span className={`mo-cov${coach.start_coverage.comparable ? "" : " off"}`}>
                Common opponents: {coach.start_coverage.shared_opponents} · Head-to-head: {coach.start_coverage.h2h_games} games
                {!coach.start_coverage.comparable && " · different leagues: team records not compared, side only"}
              </span>
            )}
            {coach && coach.start_teams && coach.start_teams.length === 2 && (
              <button type="button" className="st-link mo-how" onClick={() => setExplain(true)}>How is this computed?</button>
            )}
            <svg className="mo-trail" viewBox="0 0 260 40" role="img" aria-label="Chance after each pick">
              {coach && <line x1={6} x2={254} y1={trailY(coach.start_wp)} y2={trailY(coach.start_wp)} stroke="var(--line)" strokeDasharray="3 4" />}
              <polyline fill="none" stroke="var(--us)" strokeWidth={2.5} points={trail.map((w, k) => `${6 + (k / 10) * 248},${trailY(w)}`).join(" ")} />
              {trail.map((w, k) => <circle key={k} cx={6 + (k / 10) * 248} cy={trailY(w)} r={3} fill="var(--us)" />)}
            </svg>
            <span className="kicker" style={{ fontSize: 10 }}>One dot per pick · dashed line = start</span>
            {done && <a className="mo-plan-btn" href="#stratejaiz/plan">Open game plan →</a>}
          </div>
        </div>
      </section>


      <section className="v2-sec" id="mo-draft">
        <h3 className="v2-h3">Draft</h3>
        {error && <div className="error" role="alert">{error}</div>}
        {!coach && !error && <div className="panel skeleton">Reading the draft…</div>}

        <div className="v2-roster mo-board" role="table" aria-label="Pick board">
          <div className="mo-nowbar">
            <span className="kicker">{done ? "Draft done" : `Now: ${LABELS[seq.length]} · ${turn === "ours" ? "our pick" : "their pick"}`}</span>
            <span className="mo-dots" aria-label={`${seq.length} of 10 picks`}>
              {LABELS.map((l, k) => <i key={l} className={`${k < seq.length ? "on" : ""}${k === seq.length ? " now" : ""} ${(coach?.order[k] ?? "") === "ours" ? "us" : "them"}`} title={l} />)}
            </span>
            <span className="meta">{seq.length}/10</span>
            <span className="grow" />
            <button type="button" className="iconbtn" disabled={!seq.length} onClick={undo}>Undo</button>
            <button type="button" className="iconbtn" disabled={!seq.length} onClick={reset}>Reset draft</button>
          </div>
          <div className="mo-brow head" role="row"><span>Role</span><span>Our pick · build</span><span style={{ textAlign: "center" }}>Lane</span><span style={{ textAlign: "right" }}>Their pick · build</span></div>
          {ROLES.map((role) => {
            const o = seq.find((p) => p.who === "ours" && p.role === role);
            const t = seq.find((p) => p.who === "theirs" && p.role === role);
            const lane = score?.roles.find((r) => r.role === role)?.lane;
            const label = (p: { champion: string } | undefined) => (p ? LABELS[seq.indexOf(p as never)] : "");
            const cell = (who: "ours" | "theirs") => {
              const active = !done && turn === who;
              return (
                <button type="button" className={`mo-cell${who === "theirs" ? " r" : ""}${active ? " active" : " off"}`} disabled={!active}
                  aria-expanded={open?.who === who && open.role === role} onClick={() => setOpen(open && open.who === who && open.role === role ? null : { who, role })}>
                  {active ? `+ Pick ${ROLE_NAME[role]}` : who === "ours" ? "our turn later" : "their turn later"}
                </button>
              );
            };
            return (
              <div key={role} className="mo-rowwrap">
                <div className="mo-brow" role="row">
                  <RoleIcon role={role} />
                  {o ? <span className="mo-pick"><Portrait name={o.champion} size={40} /><span><b>{o.champion}</b> <span className="mo-tag">{label(o)}</span><PickBuild build={builds.get(`${role}:${o.champion}`)} /></span></span> : cell("ours")}
                  <span className="mo-vs">{o && t && lane ? <><b className={`num ${lane.p_win >= 0.5 ? "us-c" : "them-c"}`}>{pct(lane.p_win)}</b>
                    <button type="button" className="ds-lab" onClick={() => setLab({ champion: t.champion, role, vs: o.champion })}>lab</button></> : <span className="meta">–</span>}</span>
                  {t ? <span className="mo-pick r"><span><span className="mo-tag">{label(t)}</span> <b>{t.champion}</b><PickBuild build={builds.get(`${role}:${t.champion}`)} /></span><Portrait name={t.champion} side="them" size={40} /></span> : cell("theirs")}
                </div>
                {open && open.role === role && !done && open.who === turn && (
                  <RolePicker side={open.who} role={role} current={null} suggestions={suggestionsFor(open.who, role)} canAdd
                    champions={allChamps} byRole={meta.champions} locked={locked} used={used}
                    onPick={(c) => { if (c) pick(c, role); setOpen(null); }} onClose={() => setOpen(null)} />
                )}
              </div>
            );
          })}
        </div>

        {coach && <CoachPanel coach={coach} seq={seq} theirName={theirName} onPick={pick} />}

        <div className="mo-tabs" role="tablist">
          {([["playbook", "Their playbook"], ["bans", "Ban options"], ["series", "Fearless series"]] as const).map(([k, l]) => (
            <button key={k} type="button" role="tab" aria-selected={tab === k} onClick={() => setTab(k)}>{l}</button>
          ))}
        </div>
        {tab === "series" && <DraftShift team={setup.theirTeam} gameNumber={setup.gameNumber} locked={locked} />}
        {tab === "series" && <SeriesGrid series={setup.series} bestOf={setup.bestOf} gameNumber={setup.gameNumber} ourName={ourName} theirName={theirName}
          onResult={(g, result) => onSetup({ ...setup, series: setup.series.map((d, i) => (i === g ? { ...d, result } : d)) })}
          onRemoveLast={() => { const rest = setup.series.slice(0, -1); onSetup({ ...setup, series: rest, seriesPicks: rest.map(lockedBy), gameNumber: rest.length + 1 }); }} />}
        {tab === "bans" && (board ? <BanOptions bans={board.ban_suggestions} game={setup.gameNumber} theirName={theirName} loading={false} /> : <div className="panel skeleton">Loading ban options…</div>)}
        {tab === "playbook" && <Playbook team={setup.theirTeam} patch={patch} forDraft />}
        <div className="mo-next">
          <span className="meta">{done ? "All 10 picks are in. Open the game plan from the chance panel above." : `${seq.length} of 10 picks done`}</span>
          <span className="grow" />
          {done && <button type="button" className="iconbtn" onClick={finishGame}>Finish game {setup.gameNumber} (lock its picks for Fearless)</button>}
        </div>
      </section>

      <BuildLabDrawer target={lab} onClose={() => setLab(null)} />
      <StartExplain coach={coach} open={explain} onClose={() => setExplain(false)} />
    </div>
  );
}

function CoachPanel({ coach, seq, theirName, onPick }: {
  coach: Coach; seq: { who: string; champion: string; role: string }[]; theirName: string;
  onPick: (champion: string, role: string) => void;
}) {
  const drift = coach.drift && (
    <div className="mo-drift"><b>Unusual pick</b>
      <span>{theirName} rarely picks {coach.drift.champion} for {ROLE_NAME[coach.drift.role] ?? coach.drift.role} ({pct(coach.drift.share)} of their games <N n={coach.drift.games} lowData={coach.drift.games < 10} />).
        {coach.drift.usual ? ` Their usual ${coach.drift.usual} is not coming, so expect the unexpected and pick safe.` : " Expect the unexpected and pick safe."}</span></div>
  );
  if (coach.step >= 10) {
    return (
      drift ? <div className="mo-coach"><div className="mo-side">{drift}</div></div> : null
    );
  }
  if (coach.who === "ours") {
    const last = [...seq].reverse().find((p) => p.who === "theirs");
    const head = coach.step === 0 ? "We pick first" : last ? `They took ${last.champion}. Our move` : "Our pick";
    const why = coach.step === 0 ? "Nothing to react to yet. Take a strong pick, or take away their best one."
      : last ? `Answer their ${last.champion}, or lock a role they can't punish.` : "Fill the role where we are strongest.";
    return (
      <div className="mo-coach">
        <div className="mo-now">
          <span className="kicker">Step {coach.label} · our pick</span><h4>{head}</h4><p className="mo-why">{why}</p>
          {coach.options.length === 0 && <p className="meta">No option with games behind it for the open roles.</p>}
          {coach.options.map((o, k) => (
            <div key={o.champion} className="mo-opt">
              <span className="mo-rk">#{k + 1}</span><Portrait name={o.champion} size={38} />
              <span><b>{o.champion}</b> · {ROLE_NAME[o.role]}
                <small>{o.reason === "beats" ? <>Beats their {o.vs}: wins the lane {pct(o.p)} ({o.n} games).</>
                  : o.reason === "deny" ? <>Their most played champion ({pct(o.share)} of their games). Take it so they can't.</>
                  : <>Our comfort pick: {o.wins}/{o.games} on it.</>}{o.vs_champion && o.reason !== "beats" ? ` Scored against their usual ${o.vs_champion}.` : ""}</small>
                <small className="mo-their">{o.their_answer ? <>{o.their_answer.picks > 1 ? `Answered with ${o.their_answer.champion} ${o.their_answer.picks} of ${o.their_answer.n} times` : `Answered with ${o.their_answer.champion} once (${o.their_answer.n} games)`}</> : o.faced ? <>No repeat answer in {o.faced} games</> : <>{theirName} has never faced {o.champion}</>}</small>
              </span>
              <span className={`mo-d ${o.delta >= 0 ? "up" : "down"}`}>{pts(o.delta)}</span>
              <button type="button" className="mo-go" onClick={() => onPick(o.champion, o.role)}>Pick</button>
            </div>
          ))}
        </div>
        <div className="mo-side">
          {drift}
          {coach.threats.map((t) => (
            <div key={t.champion} className="mo-if"><span className="kicker">If they pick {t.champion} next ({pct(t.share)} of their games)</span><span>{replyText(t.reply, t.champion)}</span></div>
          ))}
        </div>
      </div>
    );
  }
  return (
    <div className="mo-coach them">
      <div className="mo-now">
        <span className="kicker">Step {coach.label} · their pick</span><h4>What did {theirName} pick?</h4>
        <span className="kicker">Their usual picks</span><p className="mo-why">Most likely first. Click what they picked.</p>
        {coach.usual.map((u) => (
          <div key={u.champion} className="mo-opt theirs">
            <span className="mo-rk">{pct(u.share)}</span><Portrait name={u.champion} side="them" size={38} />
            <span><b>{u.champion}</b> · {ROLE_NAME[u.role]} <N n={u.games} lowData={u.games < 10} /><small>{replyText(u.reply, u.champion)}</small>{u.rare && <small className="mo-their">Rare for them</small>}</span>
            <span className={`mo-d ${(u.delta ?? 0) >= 0 ? "up" : "down"}`}>{u.delta == null ? "" : pts(u.delta)}</span>
            <button type="button" className="mo-go them" onClick={() => onPick(u.champion, u.role)}>They picked</button>
          </div>
        ))}
      </div>
      <div className="mo-side">
        {drift}
        {coach.answers.length === 0 && <div className="mo-answer"><h5>How they answer</h5><span className="meta">Nothing to answer yet.</span></div>}
        {coach.answers.map((a) => (
          <div key={a.to} className="mo-answer">
            <h5>How they answer our {a.to}</h5>
            <span className="kicker">What they picked after facing {a.to}</span>
            {a.responses.length ? a.responses.map((r) => (
              <div key={r.champion} className="mo-ar"><Portrait name={r.champion} side="them" size={30} />
                <span><b>{r.champion}</b> · {ROLE_NAME[r.role ?? ""] ?? r.role} <small>{r.picks} of {r.n} times <N n={r.n} lowData={r.low_data} /></small>{r.reply && <small>{replyText(r.reply, r.champion)}</small>}</span>
                <span className="mo-act">{r.delta != null && <span className={`mo-d ${r.delta >= 0 ? "up" : "down"}`}>{pts(r.delta)}</span>}
                <button type="button" className="mo-go them sm" onClick={() => onPick(r.champion, r.role ?? "mid")}>They picked</button></span></div>
            )) : <span className="meta">{a.faced ? "Already taken, or the role is filled." : `${theirName} has never faced ${a.to}.`}</span>}
            <span className="kicker">Their champions that beat {a.to}</span>
            {a.pool.length ? a.pool.map((r) => (
              <div key={r.champion} className="mo-ar"><Portrait name={r.champion} side="them" size={30} />
                <span><b>{r.champion}</b> · {ROLE_NAME[r.role] ?? r.role} <small>wins the lane {pct(r.p)} in pro games <N n={r.n} />{r.record ? ` · they are ${r.record} on it` : ""}</small><small>{replyText(r.reply, r.champion)}</small></span>
                <span className="mo-act">{r.delta != null && <span className={`mo-d ${r.delta >= 0 ? "up" : "down"}`}>{pts(r.delta)}</span>}
                <button type="button" className="mo-go them sm" onClick={() => onPick(r.champion, r.role)}>They picked</button></span></div>
            )) : <span className="meta">None of their champions beats {a.to} (10+ games).</span>}
            <span className="mo-legend">Only from {theirName}'s own games and pro lane results. Points: how our chance moves if they pick it (includes our players' form). No guesses.</span>
          </div>
        ))}
      </div>
    </div>
  );
}
