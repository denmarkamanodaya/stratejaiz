import { Icon, type IconName } from "../ui/Icon";

export const SCREENS = [
  { key: "prep", label: "Prep", title: "Match Prep" },
  { key: "draft", label: "Draft", title: "Draft Board" },
  { key: "counters", label: "Counter", title: "Counters" },
  { key: "scout", label: "Scout", title: "Scouting" },
  { key: "champions", label: "Champs", title: "Champions" },
  { key: "review", label: "Review", title: "Turnaround" },
] as const;
export type Screen = (typeof SCREENS)[number]["key"];

/** Left icon rail (a bottom bar on phones); each screen has its own #hash so it can be bookmarked. */
export function Rail({ current }: { current: Screen }) {
  return (
    <nav className="rail" aria-label="Screens">
      <div className="logo" aria-hidden="true">S</div>
      {SCREENS.map((s) => (
        <a key={s.key} className="nav" href={`#${s.key}`} aria-current={s.key === current ? "page" : undefined}>
          <Icon name={s.key as IconName} />{s.label}
        </a>
      ))}
    </nav>
  );
}
