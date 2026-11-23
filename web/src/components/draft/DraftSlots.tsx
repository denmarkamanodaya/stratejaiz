import { Portrait } from "../Icons";
import { type GameDraft, ORDER, type Side } from "../../lib/draft";
import { ROLE_LABEL } from "../../lib/format";

interface DraftSlotsProps {
  draft: GameDraft;
  selected: number;
  ourName: string;
  theirName: string;
  onSelect: (i: number) => void;
}

const PHASES = [["Ban phase 1", 0, 6], ["Pick phase 1", 6, 12], ["Ban phase 2", 12, 16], ["Pick phase 2", 16, 20]] as const;

/** The 20 slots of the current game in pro order, blue column and red column. */
export function DraftSlots({ draft, selected, ourName, theirName, onSelect }: DraftSlotsProps) {
  const slot = (i: number) => {
    const s = draft.slots[i];
    const st = ORDER[i]!;
    const cls = ["db-slot", s ? "" : "empty", i === selected ? "next" : "", st.kind === "ban" && s ? "banned" : ""].join(" ");
    return (
      <button type="button" key={i} className={cls} onClick={() => onSelect(i)} aria-pressed={i === selected}
        aria-label={`${st.side} ${st.label}${s ? `: ${s.champion}` : ""}`}>
        <b>{st.label}</b>
        {s ? <><Portrait name={s.champion} side={draft.ourSide === st.side ? "us" : "them"} />{s.champion}{s.role && <span className="meta">{ROLE_LABEL[s.role]}</span>}</>
          : <span>{i === selected ? (st.kind === "ban" ? "Banning now…" : "Picking now…") : st.kind === "ban" ? "Ban" : "Pick"}</span>}
      </button>
    );
  };
  const team = (side: Side) => (draft.ourSide === side ? ourName : theirName);
  return (
    <div className="db-slots">
      <span className="db-colh blue">{team("blue")} (blue)</span>
      <span className="db-colh red">{team("red")} (red)</span>
      {PHASES.map(([name, a, b]) => {
        const idx = Array.from({ length: b - a }, (_, k) => a + k);
        const blue = idx.filter((i) => ORDER[i]!.side === "blue");
        const red = idx.filter((i) => ORDER[i]!.side === "red");
        return [
          <span className="db-phase lbl" key={name}>{name}</span>,
          ...Array.from({ length: Math.max(blue.length, red.length) }, (_, k) => [
            blue[k] !== undefined ? slot(blue[k]) : <span key={`b${name}${k}`} />,
            red[k] !== undefined ? slot(red[k]) : <span key={`r${name}${k}`} />,
          ]).flat(),
        ];
      })}
    </div>
  );
}
