import { pct, ROLE_LABEL, ROLES } from "../../lib/format";
import type { DraftBoard } from "../../services/api";
import { Portrait } from "../Icons";
import { N } from "../ui/N";

/** Their players' most-played champions that are still unlocked and unused. */
export function TheirComfort({ board }: { board: DraftBoard }) {
  return (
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
  );
}
