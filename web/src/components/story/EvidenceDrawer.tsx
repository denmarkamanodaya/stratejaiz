import { useEffect } from "react";
import type { Insight } from "../../services/api";
import { ReceiptChip } from "../match/StoryUpgrades";
import { CERT_TIP } from "./InsightStory";
import { N } from "../ui/N";

interface EvidenceDrawerProps { insight: Insight | null; open: boolean; onClose: () => void; children?: React.ReactNode; title?: string }

/** Evidence layer (D-122): the analyst's drawer behind a story card, with the full table, the sample
 *  sizes, how the number is computed and why it ranked; `children` holds a page's full evidence. */
export function EvidenceDrawer({ insight, open, onClose, children, title }: EvidenceDrawerProps) {
  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => { if (e.key === "Escape") onClose(); };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open, onClose]);
  return (
    <>
      <div className={`drawer-scrim${open ? " on" : ""}`} onClick={onClose} aria-hidden="true" />
      <aside className={`drawer ev-drawer${open ? " on" : ""}`} aria-label="Evidence" aria-hidden={!open}>
        <div className="drawer-h"><span className="st-kicker">Evidence{insight ? ` · ${insight.category}` : ""}</span><button type="button" className="iconbtn" onClick={onClose}>Close</button></div>
        {open && insight && (
          <div className="ev-body">
            <h2 className="st-h2">{insight.headline}</h2>
            <div className="ev-table-wrap">
              <table className="ev-table">
                <thead><tr>{insight.evidence.cols.map((c, i) => <th key={c} className={i ? "num" : ""}>{c}</th>)}</tr></thead>
                <tbody>{insight.evidence.rows.map((r, j) => <tr key={j}>{r.map((v, i) => <td key={i} className={i ? "num" : ""}>{v}</td>)}</tr>)}</tbody>
              </table>
            </div>
            <div className="ev-method"><b>How it is computed.</b> {insight.evidence.method}</div>
            <ReceiptChip r={insight.evidence.receipt} />
            {insight.ci_low != null && insight.ci_high != null ? (
              <p className="st-faint">
                95% range {Math.round(insight.ci_low * 100)}–{Math.round(insight.ci_high * 100)}% against {insight.base_label}.
                Ranked by the certain gap, the distance from the baseline to the near edge of that range: {insight.score.toFixed(2)}.
                {insight.certainty && <> <b className={`cert ${insight.certainty}`}>{insight.certainty}</b> {CERT_TIP[insight.certainty]}</>}
                {" "}{insight.n != null && <N n={insight.n} lowData={insight.low_data} />} What pros did, not orders.
              </p>
            ) : (
              <p className="st-faint">
                Ranked by how far it sits from its baseline ({insight.base_label}) and how many games back it:
                effect {insight.effect.toFixed(2)} × confidence {insight.confidence.toFixed(2)} = {insight.score.toFixed(2)}. No range: we hold no per-game spread for this measure. {insight.n != null && <N n={insight.n} lowData={insight.low_data} />} What pros did, not orders.
              </p>
            )}
          </div>
        )}
        {open && !insight && (
          <div className="ev-body">
            {title && <h2 className="st-h2">{title}</h2>}
            {children}
          </div>
        )}
      </aside>
    </>
  );
}
