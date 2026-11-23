import type { Frame } from "../../services/api";
import { clock, gold, ROLE_LABEL } from "../../lib/format";
import { Portrait } from "../Icons";
import { Icon } from "../ui/Icon";
import { N } from "../ui/N";

export interface Expectation {
  role: string; champion: string; first_r_s: number | null; r_n: number;
  first_roam_s: number | null; early_kills_per_game: number | null; player_n: number;
}

/** The most useful habit per enemy: first roam, else first ultimate, else early kills; each with n. */
function habit(e: Expectation | undefined): { text: string; t: string | null; n: number } | null {
  if (!e) return null;
  if (e.first_roam_s != null) return { text: "This player's first roam", t: clock(e.first_roam_s), n: e.player_n };
  if (e.first_r_s != null) return { text: "First ultimate usually", t: clock(e.first_r_s), n: e.r_n };
  if (e.early_kills_per_game != null) return { text: `Kills before 10:00: ${e.early_kills_per_game} per game`, t: null, n: e.player_n };
  return null;
}

/** Their five players: champion, role, level and gold now, and the habit to expect. */
export function HabitList({ frame, expectations }: { frame: Frame; expectations: Expectation[] }) {
  return (
    <div className="enemy">
      {frame.theirs.map((c) => {
        const h = habit(expectations.find((x) => x.role === c.role));
        return (
          <div className="erow" key={c.role}>
            <Portrait name={c.champion} side="them" />
            <div>
              <b>{c.champion} <span className="lbl">{ROLE_LABEL[c.role]}</span></b>
              <span className="habit">{h ? h.text : "No habit data"} · {c.level?.p50 != null && <>Lv {Math.round(c.level.p50)}, </>}{gold(c.gold?.p50)} <N n={c.gold?.n} /></span>
            </div>
            <span style={{ display: "flex", gap: 6, alignItems: "center" }}>
              {h?.t && <span className="hint"><Icon name="eye" />{h.t}</span>}{h && <N n={h.n} />}
            </span>
          </div>
        );
      })}
    </div>
  );
}
