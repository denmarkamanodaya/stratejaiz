// Angular gauge (D-154): an octagon track filled clockwise from the top, square caps. Replaces the
// round rings; the value and label sit in the middle, as before.
import { octagonTrack } from "../../lib/shapes";

interface HudGaugeProps { value: number | null; color: string; className?: string; children: React.ReactNode }

/** `value` is 0..1 (null = empty track). */
export function HudGauge({ value, color, className = "v2-ring", children }: HudGaugeProps) {
  const d = octagonTrack(120, 6, 26);
  return (
    <div className={className}>
      <svg viewBox="0 0 120 120" aria-hidden="true">
        <path d={d} fill="none" stroke="var(--panel-2)" strokeWidth={9} strokeLinejoin="miter" />
        <path d={d} fill="none" stroke={color} strokeWidth={9} strokeLinejoin="miter" strokeLinecap="butt" pathLength={100}
          strokeDasharray={100} strokeDashoffset={value == null ? 100 : 100 * (1 - Math.min(1, Math.max(0, value)))} className="v2-arc" />
      </svg>
      {children}
    </div>
  );
}
