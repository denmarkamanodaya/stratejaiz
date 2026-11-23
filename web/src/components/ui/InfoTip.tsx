import { useId, useState } from "react";

/** An [i] button whose explanation shows on hover or keyboard focus and stays open after a click. */
export function InfoTip({ text, label = "Why" }: { text: string; label?: string }) {
  const [open, setOpen] = useState(false);
  const id = useId();
  return (
    <span className={`info${open ? " open" : ""}`}>
      <button type="button" className="info-btn" aria-label={label} aria-describedby={id} aria-expanded={open}
        onClick={(e) => { e.stopPropagation(); setOpen(!open); }}>i</button>
      <span role="tooltip" id={id} className="info-tip">{text}</span>
    </span>
  );
}
