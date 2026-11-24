// Team picker (D-148): a combobox that lists every org on focus and filters only while typing.
// The native <datalist> filtered to the current text, so a filled-in team hid all the others.
import { useEffect, useMemo, useRef, useState } from "react";

interface TeamPickerProps {
  id: string;
  value: string;
  options: string[];
  onChange: (value: string) => void;
  className?: string;
  placeholder?: string;
  ariaLabel?: string;
}

/** Text box plus a full, keyboard-navigable list of orgs. */
export function TeamPicker({ id, value, options, onChange, className, placeholder = "Type a team…", ariaLabel }: TeamPickerProps) {
  const [open, setOpen] = useState(false);
  const [typed, setTyped] = useState(false); // filter only after the user types
  const [hi, setHi] = useState(0);
  const box = useRef<HTMLDivElement>(null);
  const shown = useMemo(() => {
    const q = value.trim().toLowerCase();
    return typed && q ? options.filter((o) => o.toLowerCase().includes(q)) : options;
  }, [options, value, typed]);

  useEffect(() => {
    if (!open) return;
    const onDoc = (e: MouseEvent) => { if (!box.current?.contains(e.target as Node)) setOpen(false); };
    document.addEventListener("mousedown", onDoc);
    return () => document.removeEventListener("mousedown", onDoc);
  }, [open]);
  useEffect(() => setHi(Math.max(0, shown.indexOf(value))), [open]);

  const choose = (o: string) => { onChange(o); setOpen(false); setTyped(false); };
  return (
    <div className="tp" ref={box}>
      <input id={id} value={value} placeholder={placeholder} autoComplete="off" role="combobox" aria-expanded={open}
        aria-controls={`${id}-list`} aria-label={ariaLabel} className={className}
        onFocus={(e) => { setOpen(true); setTyped(false); e.currentTarget.select(); }}
        onChange={(e) => { onChange(e.target.value); setTyped(true); setOpen(true); setHi(0); }}
        onKeyDown={(e) => {
          if (e.key === "ArrowDown") { e.preventDefault(); setOpen(true); setHi((h) => Math.min(shown.length - 1, h + 1)); }
          if (e.key === "ArrowUp") { e.preventDefault(); setHi((h) => Math.max(0, h - 1)); }
          if (e.key === "Enter" && open && shown[hi]) { e.preventDefault(); choose(shown[hi]!); }
          if (e.key === "Escape") setOpen(false);
        }} />
      <button type="button" className="tp-caret" aria-label="Show all teams" tabIndex={-1} onClick={() => { setOpen(!open); setTyped(false); }}>▾</button>
      {open && (
        <ul className="tp-list" id={`${id}-list`} role="listbox">
          {shown.map((o, i) => (
            <li key={o} role="option" aria-selected={o === value} className={i === hi ? "hi" : undefined}
              onMouseDown={(e) => { e.preventDefault(); choose(o); }} onMouseEnter={() => setHi(i)}>{o}</li>
          ))}
          {shown.length === 0 && <li className="tp-none">No team matches</li>}
        </ul>
      )}
    </div>
  );
}
