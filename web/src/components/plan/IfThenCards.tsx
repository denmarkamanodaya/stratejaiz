import { ACTION_LABEL, pct, signedPct } from "../../lib/format";
import { type IfThen, TRIGGER_LABEL } from "../../lib/plan";
import { ActionIcon, Icon, type IconName } from "../ui/Icon";
import { N } from "../ui/N";

/** Next-move words for the opponent's own cards (fight follow-ups, D-118). */
const THEIR_NEXT: Record<string, string> = {
  tower: "take a tower", dragon: "take dragon", baron: "take Baron", inhibitor: "take an inhibitor", reset: "reset",
};
const TRIGGER_ICON = (t: string): IconName =>
  t.startsWith("death") || t === "their_ace" ? "skull" : t.startsWith("kill") || t === "their_fight_won" ? "swords" : t.includes("dragon") ? "dragon" : "coin";

/** If/then cards (D-120 icon form): trigger → icon outcomes with share; Analyst view keeps the full sentences.
 *  This opponent's own cards come first (D-118), then what all pros did after a swing (M4). */
export function IfThenCards({ cards }: { cards: IfThen[] }) {
  return (
    <div className="gp-ifs">
      {cards.map((c) => (
        <div className={`gp-if icon${c.scope === "them" ? " them" : ""}`} key={c.trigger}>
          <span className="bub"><Icon name={TRIGGER_ICON(c.trigger)} /></span>
          <span className="arrow"><Icon name="ifthen" /></span>
          <div className="body">
            <b>{(TRIGGER_LABEL[c.trigger] ?? c.trigger).replace(/^If /, "")}</b>
            <div className="outs">
              {c.next.map((x) => <span className="out" key={x.action} title={c.scope === "them" ? THEIR_NEXT[x.action] : ACTION_LABEL[x.action]}><ActionIcon action={x.action} /><b className="num">{pct(x.share)}</b></span>)}
            </div>
            <span className="meta">
              {c.scope === "them" ? "their games" : <>all pros · Δ win <b className={(c.dwp_mean ?? 0) >= 0 ? "pos" : "neg"}>{signedPct(c.dwp_mean ?? 0)}</b></>} <N n={c.n} lowData={c.low_data} />
            </span>
            <span className="meta analyst-only">
              {c.scope === "them"
                ? <>Within 60 s they {c.next.map((x) => `${THEIR_NEXT[x.action] ?? x.action} ${pct(x.share)}`).join(", ")}. From their own games: expect the follow-up, set up for it.</>
                : <>Next move: {c.next.map((x) => `${ACTION_LABEL[x.action] ?? x.action} ${pct(x.share)}`).join(", ")}. Average win-chance change after the swing: {signedPct(c.dwp_mean ?? 0)}.</>}
            </span>
          </div>
        </div>
      ))}
    </div>
  );
}
