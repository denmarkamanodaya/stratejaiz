import { useRef, useState } from "react";

export interface Tab { key: string; label: string; content: React.ReactNode }

const STORAGE_KEY = "stratejaiz.draftTab";

function readTab(keys: string[]): string {
  try {
    const saved = localStorage.getItem(STORAGE_KEY);
    if (saved && keys.includes(saved)) return saved;
  } catch { /* storage unavailable */ }
  return keys[0] ?? "";
}

/** Tab panel for the live board, the Fearless series and ban options; remembers the last tab (D-106). */
export function DraftTabs({ tabs }: { tabs: Tab[] }) {
  const [active, setActive] = useState(() => readTab(tabs.map((t) => t.key)));
  const refs = useRef<(HTMLButtonElement | null)[]>([]);
  const choose = (key: string) => {
    setActive(key);
    try { localStorage.setItem(STORAGE_KEY, key); } catch { /* storage unavailable */ }
  };
  const onKey = (e: React.KeyboardEvent, i: number) => {
    if (e.key !== "ArrowRight" && e.key !== "ArrowLeft") return;
    const next = (i + (e.key === "ArrowRight" ? 1 : tabs.length - 1)) % tabs.length;
    choose(tabs[next]!.key);
    refs.current[next]?.focus();
  };
  const current = tabs.find((t) => t.key === active) ?? tabs[0];
  return (
    <section className="db-tabs-wrap">
      <div className="db-tabs" role="tablist" aria-label="Draft board">
        {tabs.map((t, i) => (
          <button key={t.key} ref={(el) => { refs.current[i] = el; }} type="button" role="tab" id={`tab-${t.key}`}
            aria-selected={t.key === current?.key} aria-controls={`panel-${t.key}`} tabIndex={t.key === current?.key ? 0 : -1}
            onClick={() => choose(t.key)} onKeyDown={(e) => onKey(e, i)}>{t.label}</button>
        ))}
      </div>
      {current && <div role="tabpanel" id={`panel-${current.key}`} aria-labelledby={`tab-${current.key}`}>{current.content}</div>}
    </section>
  );
}
