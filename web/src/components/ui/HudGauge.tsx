// Ring gauge (D-154, round again per D-156): a circle filled clockwise from the top, round caps.
// Shared by the scouting score and the draft chance; the value and label sit in the middle.

interface HudGaugeProps { value: number | null; color: string; className?: string; children: React.ReactNode }

const C = 2 * Math.PI * 52;

/** `value` is 0..1 (null = empty track). */
export function HudGauge({ value, color, className = "v2-ring", children }: HudGaugeProps) {
  const v = value == null ? 0 : Math.min(1, Math.max(0, value));
  return (
    <div className={className}>
      <svg viewBox="0 0 120 120" aria-hidden="true">
        <circle cx={60} cy={60} r={52} fill="none" stroke="var(--panel-2)" strokeWidth={10} />
        <circle cx={60} cy={60} r={52} fill="none" stroke={color} strokeWidth={10} strokeLinecap="round"
          strokeDasharray={C} strokeDashoffset={value == null ? C : C * (1 - v)} className="v2-arc" />
      </svg>
      {children}
    </div>
  );
}
