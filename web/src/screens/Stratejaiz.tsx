// Stratejaiz (D-126, D-143; mock docs/design/match-v2-mock.html): the scouting flow. Pick two
// teams (and a patch, default all data), Analyze, then the report: overall team score, quick
// insights with the "also in the data" checklist, and who they play with stats and builds.
import { Fragment, useEffect, useMemo, useRef, useState } from "react";
import { ComfortChips } from "../components/draft/TheirComfort";
import { TeamPicker } from "../components/ui/TeamPicker";
import { newestFirst } from "../lib/patches";
import { loadPrefs } from "../services/prefs";
import type { SetupState } from "../components/Setup";
import { Portrait } from "../components/Icons";
import { BuildLabDrawer, PickBuild, type LabTarget } from "../components/match/BuildLab";
import { ChangeTiles, GameShape, MirrorScore, ThesisBlock } from "../components/match/StoryUpgrades";
import { EvidenceDrawer } from "../components/story/EvidenceDrawer";
import { InsightCard } from "../components/story/InsightStory";
import { N } from "../components/ui/N";
import { RoleIcon } from "../components/ui/RoleIcon";
import { pct, ROLES } from "../lib/format";
import { ApiError, api, type Duels, type Insight, type InsightsOut, type Meta, type PickBuild as Build, type Role, type S } from "../services/api";

type Scorecard = S["ScorecardOut"];
type Lineup = S["LineupOut"];
type Book = S["PlaybookOut"];
type Org = S["OrgOut"];

interface Team { id: string; name: string; games: number }
interface Report {
  key: string; patch: string | null; their: string; ourLineup: Lineup; theirLineup: Lineup; bestLineup: Lineup; book: Book; org: Org;
  score: Scorecard; ourScore: Scorecard; usName: string; changes: S["ChangesOut"] | null; pools: S["DraftBoardOut"]["their_pools"] | null; insights: InsightsOut; heroes: InsightsOut; duels: Duels; builds: Map<string, Build>;
}

/** The last report, kept in memory so "← Scouting report" from the draft shows it again without
 *  re-analyzing; a page reload starts fresh (nothing is saved in the browser). */
let lastScout: { report: Report; usText: string; themText: string; patch: string } | null = null;
const QUICK_CHECKS = 8; // the checklist shows the top findings first; the rest open on demand
const STEPS = ["Reading their games…", "Ranking what stands out…", "Building their roster and builds…"];
const DUEL_SHOWN = ["cs", "kp", "deaths", "vision"] as const;
const DUEL_LABEL: Record<string, string> = { cs: "CS", kp: "Kill part.", deaths: "Deaths", vision: "Vision" };

/** One stat against the role average: a bar from the centre line, green when better for them. */
function Duel({ metric, rel }: { metric: string; rel: number | null | undefined }) {
  if (rel == null) return <span className="v2-duel"><span>{DUEL_LABEL[metric]}</span><span className="v2-tr" /><span className="v">–</span></span>;
  const better = metric === "deaths" ? rel < 0 : rel > 0;
  const w = Math.min(50, Math.abs(rel) * 125);
  return (
    <span className="v2-duel" title={`${DUEL_LABEL[metric]} ${rel >= 0 ? "+" : "−"}${Math.abs(Math.round(rel * 100))}% vs the role average`}>
      <span>{DUEL_LABEL[metric]}</span>
      <span className="v2-tr"><b /><i style={{ [rel >= 0 ? "left" : "right"]: "50%", width: `${w}%`, background: better ? "var(--good)" : "var(--them)" }} /></span>
      <span className="v num">{rel > 0 ? "+" : rel < 0 ? "−" : ""}{Math.abs(Math.round(rel * 100))}%</span>
    </span>
  );
}

/** Ring gauge of the overall score, 0-100; the arc grows on load. */
function Ring({ value }: { value: number | null }) {
  const C = 2 * Math.PI * 52;
  const [on, setOn] = useState(false);
  useEffect(() => { const id = requestAnimationFrame(() => setOn(true)); return () => cancelAnimationFrame(id); }, []);
  return (
    <div className="v2-ring">
      <svg viewBox="0 0 120 120" aria-hidden="true">
        <circle cx={60} cy={60} r={52} fill="none" stroke="var(--panel-2)" strokeWidth={10} />
        <circle cx={60} cy={60} r={52} fill="none" stroke="var(--them)" strokeWidth={10} strokeLinecap="round"
          strokeDasharray={C} strokeDashoffset={on && value != null ? C * (1 - value / 100) : C} className="v2-arc" />
      </svg>
      <span className="v2-val"><span><b className="num">{value ?? "–"}</b><span>of 100 · form</span></span></span>
    </div>
  );
}

/** Stratejaiz home: selection, analyzing, report. */
export function StratejaizScreen({ meta, setup, onSetup }: { meta: Meta; setup: SetupState; onSetup: (s: SetupState) => void }) {
  const teams = useMemo<Team[]>(() => [...meta.teams].map((t) => ({ id: String(t.team_id), name: String(t.name), games: Number(t.games) }))
    .sort((a, b) => a.name.localeCompare(b.name)), [meta.teams]);
  const byName = (name: string) => teams.find((t) => t.name === name.trim());
  const teamNames = useMemo(() => teams.map((t) => t.name).sort((a, b) => a.localeCompare(b)), [teams]);
  const nameOf = (id: string) => teams.find((t) => t.id === id)?.name ?? "";
  // The last report is kept while the opponent is the same; "Scout in Stratejaiz" from Orgs sets a new one.
  const keep = lastScout && lastScout.report.their === setup.theirTeam ? lastScout : null;
  const [usText, setUsText] = useState(() => keep?.usText ?? nameOf(setup.ourTeam));
  const [themText, setThemText] = useState(() => keep?.themText ?? nameOf(setup.theirTeam));
  const [patch, setPatch] = useState<string>(() => keep?.patch ?? "");
  const [patches, setPatches] = useState<string[]>([]);
  const [busy, setBusy] = useState(false);
  const [step, setStep] = useState(0);
  const [report, setReport] = useState<Report | null>(() => keep?.report ?? null);
  useEffect(() => { if (keep) window.scrollTo({ top: 0 }); }, []);
  const [error, setError] = useState<string | null>(null);
  const [evidence, setEvidence] = useState<Insight | null>(null);
  const [lab, setLab] = useState<LabTarget | null>(null);
  const ctrl = useRef<AbortController | null>(null);

  const us = byName(usText);
  const them = byName(themText);
  const same = !!us && !!them && us.id === them.id;
  const ready = !!us && !!them && !same;
  const key = ready ? `${us.id}|${them.id}|${patch}` : "";
  const docked = busy || report !== null;
  const changed = report !== null && ready && key !== report.key;

  // Patches the opponent played (the patch list follows the opponent box).
  useEffect(() => {
    if (!them) { setPatches([]); return; }
    const c = new AbortController();
    api.org(them.id, null, c.signal).then((o) => setPatches(newestFirst(o.patches))).catch(() => setPatches([]));
    return () => c.abort();
  }, [them?.id]);
  useEffect(() => { if (patch && patches.length && !patches.includes(patch)) setPatch(""); }, [patches, patch]);
  // First patch filter (Settings, D-152): "latest" starts on the opponent's newest patch.
  const scoped = useRef(!!keep);
  useEffect(() => {
    if (scoped.current || !patches.length) return;
    scoped.current = true;
    if (loadPrefs().patchScope === "latest") setPatch(patches[0]!);
  }, [patches]);

  useEffect(() => {
    if (!busy) return;
    const id = window.setInterval(() => setStep((s) => (s + 1) % STEPS.length), 600);
    return () => window.clearInterval(id);
  }, [busy]);
  useEffect(() => () => ctrl.current?.abort(), []);

  const analyze = async () => {
    if (!ready) return;
    ctrl.current?.abort();
    const c = new AbortController();
    ctrl.current = c;
    const p = patch || null;
    setBusy(true); setStep(0); setError(null);
    try {
      // Our lineup only makes the request valid, so it always uses all patches. Theirs follows the
      // patch; a role with no champion on that patch falls back to their all-patch pick (flagged).
      // "Who they play" = what they pick most (D-131); the usage-score pick is shown as their best record.
      const [ourLineup, theirPatch, theirAll, book, org, score, bestPatch, bestAll, ourScore] = await Promise.all([
        api.lineup(us.id, null, [], c.signal, "played"), p ? api.lineup(them.id, p, [], c.signal, "played") : Promise.resolve(null),
        api.lineup(them.id, null, [], c.signal, "played"), api.playbook(them.id, p, c.signal),
        api.org(them.id, p, c.signal), api.teamScorecard(them.id, c.signal),
        p ? api.lineup(them.id, p, [], c.signal) : Promise.resolve(null), api.lineup(them.id, null, [], c.signal),
        api.teamScorecard(us.id, c.signal),
      ]);
      const changes = await api.teamChanges(them.id, c.signal).catch(() => null);
      // Comfort picks per player (D-138): the draft board's pools for these two teams.
      const board = await api.draftBoard({ our_team: us.id, their_team: them.id, side: setup.side, game_number: 1, series_picks: [] }, c.signal).catch(() => null);
      const bestLineup = bestPatch && bestPatch.rows.some((r) => r.champion) ? bestPatch : bestAll;
      const theirLineup: Lineup = { ...theirAll, patch: p, rows: ROLES.map((role) => {
        const onPatch = theirPatch?.rows.find((r) => r.role === role && r.champion);
        const all = theirAll.rows.find((r) => r.role === role);
        return onPatch ?? (all ? { ...all, fallback: p !== null } : { role, champion: null, games: 0, wins: 0, n: 0, low_data: true });
      }) as Lineup["rows"] };
      const comp = (l: Lineup) => l.rows.filter((r) => r.champion).map((r) => ({ role: r.role as Role, champion: r.champion! }));
      const ours = comp(ourLineup);
      const theirs = comp(theirLineup);
      if (ours.length < 5 || theirs.length < 5) {
        throw new Error(`Not enough games to fill every role for ${ours.length < 5 ? us.name : them.name}.`);
      }
      const body = { our_team: us.id, their_team: them.id, ours, theirs, side: setup.side, game_number: 1, series_picks: [] };
      const [insights, heroes, duels, builds] = await Promise.all([
        api.insights({ ...body, scope: "opponent" }, c.signal),
        api.insights({ ...body, scope: "heroes" }, c.signal),
        api.players({ ...body, scope: "all" }, c.signal),
        api.builds({ picks: theirs.map((t) => ({ champion: t.champion, role: t.role })) }, c.signal),
      ]);
      const done: Report = { key: `${us.id}|${them.id}|${patch}`, patch: p, their: them.id, ourLineup, theirLineup, bestLineup, book, org, score, ourScore, usName: us.name, changes, pools: board?.their_pools ?? null, insights, heroes, duels,
        builds: new Map(builds.builds.map((b) => [`${b.role}:${b.champion}`, b])) };
      lastScout = { report: done, usText, themText, patch };
      setReport(done);
    } catch (e) {
      if (!c.signal.aborted) setError(e instanceof ApiError ? `${e.code}: ${e.message}` : String(e));
    } finally {
      if (!c.signal.aborted) setBusy(false);
    }
  };
  const swap = () => { setUsText(themText); setThemText(usText); };
  const openInMatch = () => {
    if (!report || !us || !them) return;
    onSetup({ ...setup, ourTeam: us.id, theirTeam: them.id, orgTeam: them.id,
      draftScope: { team: them.id, patch: report.patch } });
    window.location.hash = "stratejaiz/open";
  };

  const hint = same ? <span className="v2-hint err">Same team twice</span>
    : changed ? <span className="v2-hint">Changed · Re-analyze</span>
    : report && !busy ? (
      <nav className="v2-toc" aria-label="Report sections">
        <a href="#v2-score">Overall score</a><a href="#v2-story">Story</a><a href="#v2-quick">Quick insights</a><a href="#v2-roster">Who they play</a>
      </nav>
    ) : null;

  const pick = (
    <section className={`v2-pick${docked ? " docked" : ""}`} aria-label="Pick two teams">
      {!docked && <h1 className="v2-h1">Who are we facing?</h1>}
      <div className="v2-row">
        <div className="v2-box us"><label htmlFor="v2-us">Our team</label>
          <TeamPicker id="v2-us" value={usText} options={teamNames} className={us ? "ok" : undefined} onChange={setUsText} /></div>
        <button type="button" className="v2-swap" aria-label="Swap teams" onClick={swap}>⇄</button>
        <div className="v2-box them"><label htmlFor="v2-them">Opponent</label>
          <TeamPicker id="v2-them" value={themText} options={teamNames} className={them ? "ok" : undefined} onChange={setThemText} /></div>
        <button type="button" className="v2-analyze" disabled={!ready || busy} onClick={analyze}>{report ? "Re-analyze" : "Analyze"}</button>
      </div>
      <div className="v2-sub">
        <label className="v2-patch" htmlFor="v2-patch">Patch
          <select id="v2-patch" value={patch} onChange={(e) => setPatch(e.target.value)}>
            <option value="">All data</option>
            {patches.map((p) => <option key={p} value={p}>{p}</option>)}
          </select>
        </label>
        {hint}
      </div>
      <p className="v2-scope-note">Data: LCK, LCS, LEC and LTA pro games (2025–2026). LPL teams and international events (MSI, Worlds) aren't in this dataset.</p>
    </section>
  );

  return (
    <div className="v2">
      {!docked && pick}
      {error && <div className="error" role="alert">{error}</div>}
      {busy && (
        <>
          <div className="v2-headl-only">{pick}</div>
          <div className="v2-loading" aria-live="polite">
            <div className="v2-spinner" role="progressbar" aria-label="Analyzing" />
            <b>Analyzing…</b><span>{STEPS[step]}</span>
          </div>
        </>
      )}
      {report && !busy && <ReportView report={report} pick={pick} theirName={nameOf(report.their)}
        onOpen={setEvidence} onLab={setLab} onMatch={openInMatch} />}
      <EvidenceDrawer open={evidence !== null} insight={evidence} onClose={() => setEvidence(null)} />
      <BuildLabDrawer target={lab} onClose={() => setLab(null)} />
    </div>
  );
}

/** An insight card; Heroes cards also show the champion they are about. */
function HeroCard({ i, rank, onOpen }: { i: Insight; rank: number; onOpen: (i: Insight) => void }) {
  if (!i.champion) return <InsightCard i={i} rank={rank} onOpen={onOpen} />;
  return (
    <div className="v2-herocard">
      <Portrait name={i.champion} side="them" size={34} />
      <InsightCard i={i} rank={rank} onOpen={onOpen} />
    </div>
  );
}

function ReportView({ report, pick, theirName, onOpen, onLab, onMatch }: {
  report: Report; pick: React.ReactNode; theirName: string;
  onOpen: (i: Insight) => void; onLab: (t: LabTarget) => void; onMatch: () => void;
}) {
  const { score, ourScore, usName, duels, book, org, theirLineup, ourLineup, bestLineup, builds, patch } = report;
  const openCard = (id: string) => { const c = [...report.insights.story, ...report.insights.quiet].find((x) => x.id === id); if (c) onOpen(c); };
  const [tab, setTab] = useState<"gameplay" | "heroes">("gameplay");
  const insights = tab === "heroes" ? report.heroes : report.insights;
  const scope = patch ? `Patch ${patch}` : "All data";
  const allNote = patch ? " · all patches" : "";
  const rec = org.record;
  const players = new Map(book.roles.map((r) => [r.role, r]));
  const [allChecks, setAllChecks] = useState(false);
  useEffect(() => setAllChecks(false), [tab]);
  const checks = allChecks ? insights.quiet : insights.quiet.slice(0, QUICK_CHECKS);
  return (
    <div className="v2-report">
      <section className="v2-head" id="v2-score">
        <div className="v2-headl">
          {pick}
          <div>
            <span className="kicker">Scouting report</span>
            <h2 className="v2-h2">Scouting {theirName}<span className="v2-scope">{scope}</span></h2>
            <p className="v2-lead">{theirName} won {rec.wins} of {rec.games} games ({pct(rec.win_rate)}){patch ? ` on patch ${patch}` : ""}.</p>
          </div>
        </div>
        <div className="v2-score" aria-label="Overall team score">
          <Ring value={score.overall} />
          <div className="v2-parts">
            <span className="kicker">Overall team score · percentile vs all teams{allNote}</span>
            {score.areas.map((a) => (
              <span key={a.key} className="v2-part" title={`${a.display}${a.league_display ? ` · league ${a.league_display}` : ""} · ${a.method}`}>
                <span>{a.label}</span>
                <span className="v2-bar"><b /><i style={{ width: `${a.percentile ?? 0}%` }} /></span>
                <span className="num">{a.percentile ?? "–"} <N n={a.n} lowData={a.low_data} /></span>
              </span>
            ))}
          </div>
        </div>
      </section>

      <section className="v2-sec" id="v2-story">
        <h3 className="v2-h3">The story of {theirName}<span className="v2-scope">All patches</span></h3>
        <ThesisBlock thesis={report.insights.thesis} onCard={openCard} />
        <div className="v2-duo">
          <div className="v2-duo-c"><span className="kicker">Game shape · how their games usually go</span>
            <GameShape ours={ourScore} theirs={score} usName={usName} themName={theirName} /></div>
          <div className="v2-duo-c"><span className="kicker">Us against them · area by area</span>
            <MirrorScore ours={ourScore} theirs={score} usName={usName} themName={theirName} /></div>
        </div>
        <ChangeTiles data={report.changes} />
      </section>

      <section className="v2-sec" id="v2-quick">
        <h3 className="v2-h3">Quick insights{allNote && <span className="v2-scope">All patches</span>}</h3>
        <div className="mo-tabs" role="tablist" aria-label="Insight type">
          <button type="button" role="tab" aria-selected={tab === "gameplay"} onClick={() => setTab("gameplay")}>Gameplay insights</button>
          <button type="button" role="tab" aria-selected={tab === "heroes"} onClick={() => setTab("heroes")}>Heroes insights</button>
        </div>
        <div className="is-cards" key={tab}>{insights.story.map((i, k) => <HeroCard key={i.id} i={i} rank={k} onOpen={onOpen} />)}</div>
        {insights.quiet.length > 0 && (
          <>
            <span className="kicker">Also in the data</span>
            <ul className="v2-checks">
              {checks.map((q) => (
                <li key={q.id}><span className="v2-ck" aria-hidden="true">✓</span>
                  <button type="button" className="v2-q" onClick={() => onOpen(q)}>{q.headline} {q.n != null && <N n={q.n} lowData={q.low_data} />}{q.certainty === "maybe" && <span className="cert maybe">maybe</span>}</button></li>
              ))}
            </ul>
            {insights.quiet.length > QUICK_CHECKS && (
              <button type="button" className="st-link v2-more" onClick={() => setAllChecks(!allChecks)}>
                {allChecks ? "Show fewer" : `Show all ${insights.quiet.length} findings`}</button>
            )}
          </>
        )}
      </section>

      <section className="v2-sec" id="v2-roster">
        <h3 className="v2-h3">Who they play</h3>
        <div className="v2-roster" role="table" aria-label="Who they play">
          <div className="v2-rrow head" role="row"><span>Role</span><span /><span>Player · champion</span><span>Record</span><span>Stats vs role average{allNote}</span><span>Build{allNote}</span><span /></div>
          {ROLES.map((role) => {
            const row = theirLineup.rows.find((r) => r.role === role);
            const champ = row?.champion ?? null;
            const d = duels.duels.find((x) => x.role === role)?.theirs;
            const player = d?.player ?? players.get(role)?.player ?? "—";
            const ours = ourLineup.rows.find((r) => r.role === role)?.champion ?? null;
            const pool = report.pools?.[role];
            return (
              <Fragment key={role}>
              <div className="v2-rrow" role="row">
                <RoleIcon role={role} />
                {champ ? <Portrait name={champ} side="them" size={46} /> : <span />}
                <span className="v2-who"><b>{player}</b><small>{champ ?? "No champion with enough games"}</small>
                  {(() => { const b = bestLineup.rows.find((r) => r.role === role); return b?.champion && b.champion !== champ
                    ? <small className="v2-best">Best record: {b.champion} {b.wins}/{b.games}{b.games < 10 ? " (low data)" : ""}</small> : null; })()}</span>
                <span className="v2-rec">{row && champ ? <><b className="num">{row.wins}/{row.games}</b><small>on {champ}{"fallback" in row && row.fallback ? " · all patches" : ""} <N n={row.games} lowData={row.low_data} /></small></> : <small>–</small>}</span>
                <span className="v2-duels">{d ? DUEL_SHOWN.map((m) => <Duel key={m} metric={m} rel={d.metrics.find((x) => x.metric === m)?.rel} />) : <small className="meta">No player record</small>}</span>
                <span className="v2-build">{champ ? <PickBuild build={builds.get(`${role}:${champ}`)} /> : null}</span>
                {champ ? <button type="button" className="iconbtn" onClick={() => onLab({ champion: champ, role, vs: ours })}>Build lab</button> : <span />}
              </div>
              {pool && pool.comfort.length > 0 && (
                <div className="v2-comfort" role="row"><span className="kicker">Comfort · {pool.player}</span><ComfortChips comfort={pool.comfort} limit={5} /></div>
              )}
              </Fragment>
            );
          })}
        </div>
        <p className="v2-legend">
          Comfort: their player's most-played champions, games · win rate. Champion: the one they pick most in that role (best record shown when another champion has a better record). Record: their wins on it{patch ? ` on patch ${patch}` : ""}. Stats: each player against the average pro in that role
          (green = better for them; fewer deaths counts as better). Build: the most common core path and boots, with the pro median time of the
          first item. Overall score: a percentile against every team with 10+ games, averaged over the five areas; it describes how they have
          played (form), not a prediction. Every number shows n; under 10 games is flagged.{patch ? " The score, insights, stats and builds use all patches." : ""}
        </p>
      </section>

      <div className="v2-foot">
        <button type="button" className="iconbtn primary" onClick={onMatch}>Open the draft →</button>
      </div>
    </div>
  );
}
