import type { Insight, InsightsOut } from "../../services/api";
import { useMounted } from "../studio/motion";

/** Bar of the value against its baseline (tick), coloured by who the insight is about. */
export function Compare({ i }: { i: Insight }) {
  const on = useMounted(i.id);
  const lo = Math.min(i.value, i.baseline);
  const hi = Math.max(i.value, i.baseline);
  const pad = (hi - lo) * 0.6 || Math.abs(hi) * 0.2 || 1;
  const min = lo - pad;
  const max = hi + pad;
  const x = (v: number) => ((v - min) / (max - min)) * 100;
  return (
    <span className="is-cmp" aria-hidden="true">
      <span className="track" />
      <span className={`fill ${i.tone}`} style={{ left: `${on ? x(lo) : x(i.baseline)}%`, width: `${on ? x(hi) - x(lo) : 0}%` }} />
      <span className="base" style={{ left: `${x(i.baseline)}%` }} />
      <span className="lab" style={{ left: `${x(i.baseline)}%` }}>{i.base_label}</span>
    </span>
  );
}

/** One story card: category, rank, big number with n, the bar against its baseline and the "so what". */
export function InsightCard({ i, rank, onOpen }: { i: Insight; rank: number; onOpen: (i: Insight) => void }) {
  return (
    <button type="button" className="is-card" onClick={() => onOpen(i)} style={{ animationDelay: `${rank * 70}ms` }}>
      <span className="top"><span className={`tag ${i.tone}`}>{i.category}</span><span className="rank">#{rank + 1}</span></span>
      <span className="big num">{i.big}{i.n != null && <span className={`sup${i.low_data ? " low" : ""}`}>n {i.n}</span>}</span>
      <Compare i={i} />
      <span className="so">{i.headline}</span>
      <span className="more">Evidence →</span>
    </button>
  );
}

interface InsightStoryProps { data: InsightsOut | null; onOpen: (i: Insight) => void; onAll: () => void; allLabel: string; showHead?: boolean }

/** Story layer (D-122): headline, lead, the ranked cards and the quiet line of near-average findings. */
export function InsightStory({ data, onOpen, onAll, allLabel, showHead = true }: InsightStoryProps) {
  if (!data) return <p className="st-faint">Ranking what stands out…</p>;
  return (
    <section className="is-story">
      {showHead && <div className="is-head"><h1 className="is-h1">{data.headline}</h1><p className="is-lead">{data.lead}</p></div>}
      <span className="st-kicker">What stands out · ranked by how unusual and how sure</span>
      <div className="is-cards">{data.story.map((i, k) => <InsightCard key={i.id} i={i} rank={k} onOpen={onOpen} />)}</div>
      <div className="is-quiet">
        <span className="st-kicker">Also in the data</span>
        {data.quiet.slice(0, 4).map((q) => <button key={q.id} type="button" className="is-q" onClick={() => onOpen(q)}>{q.headline}</button>)}
        <button type="button" className="st-link" onClick={onAll}>{allLabel} →</button>
      </div>
    </section>
  );
}
