import { Icon, type IconName } from "../ui/Icon";

export const SCREENS = [
  { key: "champions", label: "Champs", title: "Champions" },
  { key: "orgs", label: "Orgs", title: "Orgs" },
  { key: "draft", label: "Draft", title: "Draft Board" },
  { key: "prep", label: "Prep", title: "Match Prep" },
  { key: "counters", label: "Counter", title: "Counters" },
  { key: "review", label: "Review", title: "Turnaround" },
  { key: "settings", label: "Settings", title: "Settings" },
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
