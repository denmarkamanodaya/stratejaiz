// Play the plan v2 (D-133): the displayed clock eases toward the story clock, so tokens glide and
// bars tween between the engine's 30 s frames instead of jumping. Reduced motion snaps.
import { useEffect, useRef, useState } from "react";

const STEP_MS = 240; // one 30 s step while playing
const JUMP_MS = 520; // a beat jump or a scrub

/** The clock to draw: follows `t`, easing over a step or a jump. */
export function useGlide(t: number): number {
  const [shown, setShown] = useState(t);
  const from = useRef(t);
  const shownRef = useRef(t);
  shownRef.current = shown;
  useEffect(() => {
    if (window.matchMedia?.("(prefers-reduced-motion: reduce)").matches) { setShown(t); return; }
    from.current = shownRef.current;
    const start = performance.now();
    const dur = Math.abs(t - from.current) > 30 ? JUMP_MS : STEP_MS;
    let raf = 0;
    const tick = (now: number) => {
      const k = Math.min(1, (now - start) / dur);
      const e = dur === JUMP_MS ? 1 - (1 - k) ** 3 : k;
      setShown(from.current + (t - from.current) * e);
      if (k < 1) raf = requestAnimationFrame(tick);
    };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, [t]);
  return shown;
}
