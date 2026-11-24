// One Ask answer (PQ Q4): engine numbers highlighted with their n, low-data stripes, "Options, not
// orders", screen links and clickable suggestions. Every sentence comes from the engine's templates.
import type { AskOut, AskPart } from "../../services/api";

/** Slot names as a coach reads them, for the "I read this as…" line. */
const SLOT_LABEL: Record<string, string> = {
  team: "Team", opp: "Opponent", champion: "Champion", champ: "Champion", champion2: "Versus", champ2: "Versus",
  role: "Role", side: "Side", patch: "Patch", objective: "Objective", trigger: "Trigger", area: "Area", metric: "Metric",
};

/** Plain-words label for a slot key; unknown keys lose underscores and get a capital. */
const slotLabel = (k: string) => SLOT_LABEL[k] ?? (k.charAt(0).toUpperCase() + k.slice(1).replace(/_/g, " "));

/** Plain-text form of an answer, for read-aloud. */
export function answerText(out: AskOut): string {
  if (out.status !== "answered") return out.status === "clarify" ? "I need one more detail. Pick a suggestion." : "I couldn't read that question. Try a suggestion.";
  const body = out.parts.map((p) => p.text).join("");
  const opts = out.options.map((o) => `${o.label}: ${o.detail}`).join(". ");
  return opts ? `${body} Options: ${opts}` : body;
}

function NChip({ n, low }: { n: number | null | undefined; low: boolean | null | undefined }) {
  if (n == null) return null;
  return <span className={`n ask-n${low ? " low" : ""}`} title={low ? "Low data: fewer than 10 games" : "Sample size"}>n {n}{low ? " · low data" : ""}</span>;
}

function Part({ p }: { p: AskPart }) {
  if (p.kind === "text") return <>{p.text}</>;
  return (
    <span className={`ask-num${p.low_data ? " low" : ""}`}>
      <b className="num">{p.text}</b><NChip n={p.n} low={p.low_data} />
    </span>
  );
}

export interface AskAnswerProps {
  /** The engine's answer. */
  out: AskOut;
  /** Asks a suggestion as a new question. */
  onAsk: (q: string) => void;
  /** Follows a screen link (hash route) and closes the drawer. */
  onCite: (href: string) => void;
}

/** Renders one answer: the read-back line, parts, options, links and suggestions. */
export function AskAnswer({ out, onAsk, onCite }: AskAnswerProps) {
  const slots = Object.entries(out.slots).filter(([k]) => !k.endsWith("_id")); // ids are internal
  return (
    <div className={`ask-answer ask-${out.status}`}>
      {(slots.length > 0 || out.note) && (
        <p className="ask-read">
          <span className="kicker">I read this as</span>{" "}
          {slots.map(([k, v]) => <span key={k} className="ask-slot"><i>{slotLabel(k)}</i> {v}</span>)}
          {out.note && <span className="ask-note">{out.note}</span>}
        </p>
      )}
      {out.status === "answered" && out.parts.length > 0 && <p className="ask-body">{out.parts.map((p, i) => <Part key={i} p={p} />)}</p>}
      {out.status === "clarify" && <p className="ask-body">I need one more detail. Pick one:</p>}
      {out.status === "unknown" && <p className="ask-body">I couldn't match that to a question I can answer from the data. Try one of these:</p>}
      {out.options.length > 0 && (
        <div className="ask-options">
          <span className="kicker">Options, not orders</span>
          <ol>
            {out.options.map((o, i) => (
              <li key={i}><b>{o.label}</b> <span>{o.detail}</span> <NChip n={o.n} low={o.low_data} /></li>
            ))}
          </ol>
        </div>
      )}
      {out.suggestions.length > 0 && (
        <div className="ask-sugs">
          {out.suggestions.map((s) => <button key={s} type="button" className="ask-chip" onClick={() => onAsk(s)}>{s}</button>)}
        </div>
      )}
      {out.cites.length > 0 && (
        <div className="ask-cites">
          <span className="kicker">From</span>
          {out.cites.map((c) => (
            <a key={c.href + c.label} href={c.href} onClick={(e) => { e.preventDefault(); onCite(c.href); }}>{c.label} →</a>
          ))}
        </div>
      )}
    </div>
  );
}
