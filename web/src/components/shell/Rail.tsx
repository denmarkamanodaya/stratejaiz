import { Icon, type IconName } from "../ui/Icon";

/** Rail (D-123, D-126): the Match room, the clean Match V2 scouting flow, then the Library. */
export const SCREENS = [
  { key: "match", label: "Match", title: "Match", group: "flow", icon: "opponent" },
  { key: "match2", label: "Match V2", title: "Match V2", group: "flow", icon: "target" },
  { key: "champions", label: "Champs", title: "Champions", group: "library", icon: "champions" },
  { key: "teams", label: "Teams", title: "Teams", group: "library", icon: "orgs" },
  { key: "settings", label: "Settings", title: "Settings", group: "library", icon: "settings" },
] as const;
export type Screen = (typeof SCREENS)[number]["key"];

/** Left icon rail; each screen has its own #hash so it can be bookmarked. */
export function Rail({ current }: { current: Screen }) {
  const link = (s: (typeof SCREENS)[number]) => (
    <a key={s.key} className="nav" href={`#${s.key}`} aria-current={s.key === current ? "page" : undefined}>
      <Icon name={s.icon as IconName} />{s.label}
    </a>
  );
  return (
    <nav className="rail" aria-label="Screens">
      <div className="logo" aria-hidden="true">S</div>
      {SCREENS.filter((s) => s.group === "flow").map(link)}
      <span className="rail-sep" aria-hidden="true" />
      <span className="rail-group">Library</span>
      {SCREENS.filter((s) => s.group === "library").map(link)}
    </nav>
  );
}
