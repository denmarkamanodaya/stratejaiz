import { useEffect, useState } from "react";

/** True one frame after mount, so values can animate from their start state (D-121). Re-arms when `key` changes. */
export function useMounted(key: unknown = null): boolean {
  const [on, setOn] = useState(false);
  useEffect(() => {
    setOn(false);
    const id = requestAnimationFrame(() => requestAnimationFrame(() => setOn(true)));
    return () => cancelAnimationFrame(id);
  }, [key]);
  return on;
}

export interface TipState { x: number; y: number; html: React.ReactNode }

/** A small floating tooltip that follows the pointer; charts call `show` on hover and `hide` on leave. */
export function useTip() {
  const [tip, setTip] = useState<TipState | null>(null);
  const show = (e: React.MouseEvent, html: React.ReactNode) => setTip({ x: e.clientX, y: e.clientY, html });
  const hide = () => setTip(null);
  const node = tip ? (
    <div className="st-tip" role="tooltip" style={{ left: Math.min(window.innerWidth - 300, tip.x + 14), top: tip.y + 14 }}>{tip.html}</div>
  ) : null;
  return { show, hide, node };
}
