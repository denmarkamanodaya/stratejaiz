// Draft story layer (D-124, approved mock docs/design/draft-story-mock.html): one headline per draft
// phase, ranked draft cards (effect x confidence) with a suggested option, the win-chance trail
// across phases, and the evidence drawer. Numbers come from POST /v1/draft/story.
import { useEffect, useRef, useState } from "react";
import type { GameDraft } from "../../lib/draft";
import { assignRoles, bansOf, picksOf } from "../../lib/draft";
import { pct } from "../../lib/format";
import { ApiError, api, type DraftInsight, type DraftStory as Story } from "../../services/api";
import { Portrait } from "../Icons";
import { EvidenceDrawer } from "../story/EvidenceDrawer";
import { Compare } from "../story/InsightStory";

const DEBOUNCE_MS = 200;
const PHASES = [["ban1", "Ban phase 1"], ["pick1", "Pick phase 1"], ["ban2", "Ban phase 2"], ["pick2", "Pick phase 2"], ["done", "Draft done"]] as const;

interface DraftStoryProps {
  ourTeam: string; theirTeam: string; side: "blue" | "red"; draft: GameDraft;
  seriesPicks: string[][]; patch: string | null; byRole: Record<string, string[]>;
}

/** One draft card: category, rank, portrait + big number with n, the bar against its baseline, the
 *  finding and the option it suggests. NEW marks a card that was not in the previous story. */
function DraftCard({ i, rank, isNew, onOpen }: { i: DraftInsight; rank: number; isNew: boolean; onOpen: (i: DraftInsight) => void }) {
  return (
    <button type="button" className="is-card dst-card" onClick={() => onOpen(i)} style={{ animationDelay: `${rank * 70}ms` }}>
      {isNew && <span className="dst-new">NEW</span>}
      <span className="top"><span className={`tag ${i.tone}`}>{i.category}</span><span className="rank">#{rank + 1}</span></span>
      <span className="dst-big">
        {i.champion && <Portrait name={i.champion} side={i.them ? "them" : "us"} size={38} />}
        <span className="big num">{i.big}{i.n != null && <span className={`sup${i.low_data ? " low" : ""}`}>n {i.n}</span>}</span>
      </span>
      <Compare i={i} />
      <span className="so">{i.headline}</span>
      <span className="dst-act">{i.action}</span>
      <span className="more">Evidence →</span>
    </button>
  );
}

/** Small line of the draft estimate after each phase reached in this draft; dashed = even start. */
function Trail({ points, start }: { points: number[]; start: number }) {
  const X = (k: number) => 6 + (k / 4) * 248;
  const Y = (w: number) => 40 - ((w - 0.45) / 0.2) * 34;
  return (
    <svg className="dst-spark" viewBox="0 0 260 46" role="img" aria-label="Draft win chance after each phase">
      <line x1={6} x2={254} y1={Y(start)} y2={Y(start)} stroke="var(--line)" strokeDasharray="3 4" />
      <polyline fill="none" stroke="var(--us)" strokeWidth={2.5} points={points.map((w, k) => `${X(k)},${Y(w)}`).join(" ")} />
      {points.map((w, k) => <circle key={k} cx={X(k)} cy={Y(w)} r={3.5} fill="var(--us)" />)}
    </svg>
  );
}

/** Top of the Draft zone: the draft told as a story that re-ranks after every pick and ban. */
export function DraftStory({ ourTeam, theirTeam, side, draft, seriesPicks, patch, byRole }: DraftStoryProps) {
  const [story, setStory] = useState<Story | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [open, setOpen] = useState<{ insight: DraftInsight | null; all: boolean }>({ insight: null, all: false });
  const [trail, setTrail] = useState<Partial<Record<string, number>>>({});
  const prevIds = useRef<Set<string>>(new Set());
  const [fresh, setFresh] = useState<Set<string>>(new Set());
  const ours = assignRoles(picksOf(draft, "ours"), byRole);
  const theirs = assignRoles(picksOf(draft, "theirs"), byRole);
  const bans = bansOf(draft);
  const key = JSON.stringify({ ourTeam, theirTeam, side, ours, theirs, bans, seriesPicks, patch });

  useEffect(() => { setTrail({}); prevIds.current = new Set(); }, [ourTeam, theirTeam]);

  useEffect(() => {
    const ctrl = new AbortController();
    const timer = window.setTimeout(() => {
      api.draftStory({ our_team: ourTeam, their_team: theirTeam, side, ours, theirs, bans, series_picks: seriesPicks, patch }, ctrl.signal)
        .then((s) => {
          const ids = new Set(s.story.map((i) => i.id));
          setFresh(prevIds.current.size ? new Set([...ids].filter((id) => !prevIds.current.has(id))) : new Set());
          prevIds.current = ids;
          setTrail((t) => ({ ...t, [s.phase]: s.win_chance }));
          setStory(s);
          setError(null);
        })
        .catch((e) => { if (!ctrl.signal.aborted) setError(e instanceof ApiError ? e.message : String(e)); });
    }, DEBOUNCE_MS);
    return () => { window.clearTimeout(timer); ctrl.abort(); };
    // `key` captures every input of the request.
  }, [key]);

  if (error) return <div className="error">{error}</div>;
  if (!story) return <p className="st-faint">Reading the draft…</p>;
  const reached = PHASES.findIndex(([k]) => k === story.phase);
  const points = PHASES.slice(0, reached + 1).map(([k]) => trail[k]).filter((w): w is number => w != null);
  const prevW = points.length >= 2 ? points[points.length - 2]! : null;
  const delta = prevW == null ? null : story.win_chance - prevW;
  return (
    <section className="dst" aria-label="Draft story">
      <div className="dst-phases" role="list" aria-label="Draft phase">
        {PHASES.map(([k, label], i) => (
          <span key={k} role="listitem" className={`dst-phase${i < reached ? " done" : ""}${i === reached ? " on" : ""}`} aria-current={i === reached ? "step" : undefined}>
            <span className="dot" />{label}
          </span>
        ))}
      </div>
      <div className="dst-head">
        <div>
          <span className="kicker">The draft story · {story.phase_label}</span>
          <h3 className="dst-h1">{story.headline}</h3>
          <p className="dst-lead">{story.lead}</p>
        </div>
        <div className="dst-gauge">
          <span className="kicker">Draft win chance (estimate)</span>
          <span className={`big num ${story.win_chance >= 0.5 ? "us-c" : "them-c"}`}>{pct(story.win_chance, 1)}</span>
          {story.phase === "done" ? <span className="kicker">final estimate · the plan below uses this comp</span>
            : delta == null ? <span className="kicker">even start {pct(story.start_wp, 1)} ({side} side)</span>
            : <span className={`dst-delta ${delta >= 0 ? "up" : "down"}`}>{delta >= 0 ? "+" : "−"}{Math.abs(delta * 100).toFixed(1)} pts since last phase</span>}
          {points.length > 0 && <Trail points={points} start={story.start_wp} />}
        </div>
      </div>
      <span className="st-kicker">What matters now · ranked by how big and how sure</span>
      {story.story.length > 0
        ? <div className="is-cards">{story.story.map((i, k) => <DraftCard key={i.id} i={i} rank={k} isNew={fresh.has(i.id)} onOpen={(x) => setOpen({ insight: x, all: false })} />)}</div>
        : <p className="st-faint">Nothing stands out for this phase yet: no finding clears the bar with enough games.</p>}
      <div className="is-quiet">
        <span className="st-kicker">Also in the data</span>
        {story.quiet.slice(0, 4).map((q) => <button key={q.id} type="button" className="is-q" onClick={() => setOpen({ insight: q, all: false })}>{q.headline}</button>)}
        <button type="button" className="st-link" onClick={() => setOpen({ insight: null, all: true })}>All draft evidence →</button>
      </div>
      <EvidenceDrawer open={open.insight !== null || open.all} insight={open.insight} onClose={() => setOpen({ insight: null, all: false })} title="All draft evidence">
        <table className="ev-table">
          <thead><tr><th>Finding</th><th className="num">Score</th><th className="num">n</th></tr></thead>
          <tbody>{[...story.story, ...story.quiet].map((i) => (
            <tr key={i.id}><td><button type="button" className="is-q" onClick={() => setOpen({ insight: i, all: false })}>{i.category}: {i.headline}</button></td>
              <td className="num">{i.score.toFixed(2)}</td><td className="num">{i.n ?? "–"}</td></tr>
          ))}</tbody>
        </table>
        <p className="st-faint">Every finding the draft story considered, ranked by effect × n / (n + K). Low data is flagged, never hidden.</p>
      </EvidenceDrawer>
    </section>
  );
}
