import type { Frame } from "../services/api";
import { clock, gold, pct, ROLE_LABEL } from "../lib/format";
import { ChampIcon, ItemIcon } from "./Icons";

const riskChip = (p: number, lowData: boolean) => (
  <>
    <span className={`chip ${p >= 0.35 ? "bad" : p >= 0.18 ? "warn" : "ok"}`}>{p >= 0.35 ? "high" : p >= 0.18 ? "medium" : "low"}</span>
    {lowData && <span className="chip low">low data</span>}
  </>
);

/** Our five players at the scrubbed minute: level, gold, items, next item, safe line, gank risk. */
export function PlayerCards({ frame }: { frame: Frame }) {
  const jungler = frame.enemy_jungler?.zones[0];
  return (
    <div className="cards">
      {frame.ours.map((c) => (
        <div className="card" key={c.role}>
          <div className="card-h">
            <div className="who"><ChampIcon name={c.champion} size={32} /><span className="role">{ROLE_LABEL[c.role]}</span><b>{c.champion}</b></div>
            <div className="meta num">
              {c.level?.p50 != null && <>Lv {Math.round(c.level.p50)} · </>}{gold(c.gold?.p50)} earned
              {c.gold?.scope === "role" && " (role median)"} <span>(n {c.gold?.n ?? 0})</span>
            </div>
          </div>
          <div className="items">
            {c.inventory.items.map((it) => (
              <span className="item" key={String(it.item)}><ItemIcon name={String(it.item)} size={20} />{String(it.item)} <span className="meta">{pct(Number(it.share))}</span></span>
            ))}
            <span className="meta">
              {c.inventory.items.length ? "share of pro games owning it at this minute" : "no item owned by 25%+ of pro games yet"}
              {" "}({c.inventory.scope}, n {c.inventory.n}){c.inventory.low_data && <> <span className="chip low">low data</span></>}
            </span>
          </div>
          {c.next_item && (
            <div className="line">Next: <ItemIcon name={c.next_item.item} size={20} /> <b>{c.next_item.item}</b> · usually bought at <span className="mono">{clock(c.next_item.typical_s ?? 0)}</span>
              <span className="meta">({pct(c.next_item.share)} of games, n {c.next_item.n})</span></div>
          )}
          {c.safe_line && (
            <div className="line">Safe line on map: <span className="mono">60%</span> of this champion's deaths at this stage
              happen past it <span className="meta">(n {c.safe_line.n})</span>{c.safe_line.low_data && <span className="chip low">low data</span>}</div>
          )}
          {c.gank_risk && (
            <div className="line">Gank risk next 60 s: <span className="mono">{pct(c.gank_risk.p)}</span> {riskChip(c.gank_risk.p, c.gank_risk.low_data)}
              <span className="meta">(n {c.gank_risk.n})</span></div>
          )}
          {c.role === "jungle" && jungler && (
            <div className="line">Their jungler most often seen: <b>{String(jungler.zone).replaceAll("_", " ")}</b>
              (<span className="mono">{pct(Number(jungler.p))}</span>) <span className="meta">(n {frame.enemy_jungler?.n})</span>
              {frame.enemy_jungler?.low_data && <span className="chip low">low data</span>}</div>
          )}
        </div>
      ))}
    </div>
  );
}
