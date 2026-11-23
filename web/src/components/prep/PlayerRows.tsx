import { useState } from "react";
import type { Frame } from "../../services/api";
import { clock, gold, kGold, pct, ROLE_LABEL } from "../../lib/format";
import { ItemIcon, Portrait } from "../Icons";
import { Icon } from "../ui/Icon";
import { N } from "../ui/N";

/** Gank-risk band; thresholds 0.18 / 0.35 as in the P8 cards. */
const risk = (p: number): readonly [string, string] => (p >= 0.35 ? ["high", "High"] : p >= 0.18 ? ["med", "Med"] : ["low", "Low"]);

/** One row per player (level, gold, items, next item, gank risk); a click opens the detail with n. */
export function PlayerRows({ frame }: { frame: Frame }) {
  const [open, setOpen] = useState<string | null>(null);
  const jungler = frame.enemy_jungler?.zones[0];
  return (
    <div>
      {frame.ours.map((c) => {
        const r = c.gank_risk ? risk(c.gank_risk.p) : null;
        const isOpen = open === c.role;
        return (
          <div key={c.role}>
            <button className="prow" type="button" aria-expanded={isOpen} onClick={() => setOpen(isOpen ? null : c.role)}
              aria-label={`${ROLE_LABEL[c.role]} ${c.champion}: details`}>
              <Portrait name={c.champion} />
              <span className="rl">{ROLE_LABEL[c.role]}</span>
              <span className="lv">Lv {c.level?.p50 != null ? Math.round(c.level.p50) : "–"}<small>{kGold(c.gold?.p50)}</small></span>
              <span className="items">
                {c.inventory.items.map((it) => <ItemIcon key={String(it.item)} name={String(it.item)} />)}
                {c.next_item && <ItemIcon name={c.next_item.item} next />}
              </span>
              <span className="risk">{r ? <><i className={r[0]} />{r[1]} gank</> : <span className="meta">–</span>}</span>
              <span className="chev"><Icon name="chev" /></span>
            </button>
            {isOpen && (
              <div className="pdetail">
                <div><b>{c.champion}</b> · Level {c.level?.p50 != null ? Math.round(c.level.p50) : "n/a"}, {gold(c.gold?.p50)} earned
                  {c.gold?.scope === "role" ? " (role median)" : " (pro median)"} <N n={c.gold?.n} /></div>
                <div>Owned by 25%+ of pro games at this minute: {c.inventory.items.length
                  ? c.inventory.items.map((it) => `${String(it.item)} ${pct(Number(it.share))}`).join(", ") : "nothing yet"} ({c.inventory.scope}) <N n={c.inventory.n} lowData={c.inventory.low_data} /></div>
                {c.next_item && <div>Next item <b>{c.next_item.item}</b>, usually bought at <span className="num">{clock(c.next_item.typical_s ?? 0)}</span> ({pct(c.next_item.share)} of games) <N n={c.next_item.n} /></div>}
                {c.gank_risk && <div>Gank risk in the next 60 s: <b>{pct(c.gank_risk.p)}</b> <N n={c.gank_risk.n} lowData={c.gank_risk.low_data} /></div>}
                {c.safe_line && <div>Safe line: 60% of this champion's deaths at this stage happen past the gold dash on the map <N n={c.safe_line.n} lowData={c.safe_line.low_data} /></div>}
                {c.role === "jungle" && jungler && <div>Their jungler is most often seen in <b>{String(jungler.zone).replaceAll("_", " ")}</b> ({pct(Number(jungler.p))}) <N n={frame.enemy_jungler?.n} lowData={frame.enemy_jungler?.low_data} /></div>}
              </div>
            )}
          </div>
        );
      })}
    </div>
  );
}
