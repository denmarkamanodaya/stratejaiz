import { pct, ROLE_LABEL, ROLES } from "../../lib/format";
import type { DraftBoard } from "../../services/api";
import { Portrait } from "../Icons";
import { N } from "../ui/N";

type Comfort = DraftBoard["their_pools"][string];

/** One player's comfort picks as chips: portrait, name, games · win rate, n when low data. */
export function ComfortChips({ comfort, limit }: { comfort: NonNullable<Comfort>["comfort"]; limit?: number }) {
  const shown = limit ? comfort.slice(0, limit) : comfort;
  return (
    <div className="pp">
      {shown.map((c) => (
        <span className="c" key={c.champion} title={`${c.champion}: ${c.n} games, ${pct(c.wr)} WR`}>
          <Portrait name={c.champion} side="them" />{c.champion}<span className="n">{c.n}g · {pct(c.wr)}</span>{c.low_data && <N n={c.n} lowData />}
        </span>
      ))}
      {shown.length === 0 && <span className="meta">No unlocked comfort picks left.</span>}
    </div>
  );
}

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
            <ComfortChips comfort={pool.comfort} />
          </div>
        );
      })}
    </section>
  );
}
