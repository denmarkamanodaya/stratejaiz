// Play the plan v2 (D-133): one team's champions with level ring, gold vs lane opponent and items.
import { clock } from "../../../lib/format";
import { frameAt, itemsAt, statsAt, type StoryPlayer } from "../../../lib/storyFrames";
import { ItemIcon, Portrait } from "../../Icons";
import { N } from "../../ui/N";

interface ChampionRailProps {
  team: "ours" | "theirs"; name: string; players: StoryPlayer[]; foes: StoryPlayer[]; t: number;
  follow: string | null; glow: Set<string>; onFollow: (key: string) => void;
}

const RING = 2 * Math.PI * 22;

/** Left (us) or right (them) rail beside the map. */
export function ChampionRail({ team, name, players, foes, t, follow, glow, onFollow }: ChampionRailProps) {
  const side = team === "ours" ? "us" : "them";
  return (
    <aside className={`s2r ${side}`} aria-label={`${name} champions`}>
      <h3>{name}</h3>
      {players.map((p) => {
        const key = `${p.team}:${p.role}`;
        const { gold, level } = statsAt(p, t);
        const foe = foes.find((f) => f.role === p.role);
        const diff = foe ? gold - statsAt(foe, t).gold : 0;
        const f = frameAt(p, t);
        const slots = itemsAt(p, t).slice(0, 6);
        return (
          <button key={key} type="button" className={`s2r-row${follow === key ? " follow" : ""}${follow && follow !== key ? " dim" : ""}`}
            onClick={() => onFollow(key)} aria-pressed={follow === key} title={`Follow ${p.champion} on the map`}>
            <span className={`s2r-av${glow.has(key) ? " glow" : ""}`}>
              <svg viewBox="0 0 48 48" aria-hidden="true"><circle cx="24" cy="24" r="22" className="s2r-ring0" />
                <circle cx="24" cy="24" r="22" className={`s2r-ring ${side}`} strokeDasharray={RING} strokeDashoffset={RING * (1 - Math.min(18, level) / 18)} /></svg>
              <Portrait name={p.champion} side={side} size={36} />
              <span className="s2r-lv num">{Math.floor(level)}</span>
            </span>
            <span className="s2r-info">
              <span className="s2r-top"><b>{p.champion}</b>
                <span className="num s2r-g">{(gold / 1000).toFixed(1)}k {foe && <span className={diff >= 0 ? "up" : "down"}>{diff >= 0 ? "▲" : "▼"}{Math.abs(diff)}</span>}</span></span>
              <span className="s2r-slots">
                {Array.from({ length: 6 }, (_, i) => {
                  const it = slots[i];
                  if (it) return <span key={it} className="s2r-slot new" title={it}><ItemIcon name={it} /></span>;
                  if (i === slots.length && f.next_item) {
                    return <span key={`${i}-g-${f.next_item}`} className="s2r-slot ghost" title={`Next: ${f.next_item}${f.next_s != null ? `, usually by ${clock(f.next_s)}` : ""}`}>
                      <ItemIcon name={f.next_item} />{f.next_s != null && <small className="num">{clock(f.next_s)}</small>}</span>;
                  }
                  return <span key={`${i}-e`} className="s2r-slot" />;
                })}
              </span>
              <span className="s2r-n"><N n={p.n} lowData={p.low_data} /></span>
            </span>
          </button>
        );
      })}
    </aside>
  );
}
