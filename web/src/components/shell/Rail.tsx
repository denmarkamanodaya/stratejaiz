import { Icon, type IconName } from "../ui/Icon";

/** Rail (D-143): Stratejaiz (scout, draft, game plan), then the Library. */
export const SCREENS = [
  { key: "stratejaiz", label: "Stratejaiz", title: "Stratejaiz", group: "flow", icon: "target" },
  { key: "champions", label: "Champions", title: "Champions", group: "library", icon: "champions" },
  { key: "orgs", label: "Orgs", title: "Orgs", group: "library", icon: "orgs" },
  { key: "settings", label: "Settings", title: "Settings", group: "library", icon: "settings" },
] as const;
export type Screen = (typeof SCREENS)[number]["key"];

/** Left icon rail; each screen has its own #hash so it can be bookmarked. Ask (PQ) sits at the foot. */
export function Rail({ current, onAsk, askOpen }: { current: Screen; onAsk: () => void; askOpen: boolean }) {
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
      <button type="button" className="nav ask-launch" onClick={onAsk} aria-expanded={askOpen} aria-keyshortcuts="/" title="Ask stratejaiz (/)">
        <Icon name="sparkle" />Ask<kbd>/</kbd>
      </button>
    </nav>
  );
}
