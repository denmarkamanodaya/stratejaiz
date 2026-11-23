import { type ReactNode, useId, useState } from "react";

interface InfoTipProps {
  /** Plain-text explanation, or a designed card (`wide` gives it more room). */
  text?: string;
  children?: ReactNode;
  label?: string;
  wide?: boolean;
}

/** An [i] button whose explanation shows on hover or keyboard focus and stays open after a click. */
export function InfoTip({ text, children, label = "Why", wide = false }: InfoTipProps) {
  const [open, setOpen] = useState(false);
  const id = useId();
  return (
    <span className={`info${open ? " open" : ""}`}>
      <button type="button" className="info-btn" aria-label={label} aria-describedby={id} aria-expanded={open}
        onClick={(e) => { e.stopPropagation(); setOpen(!open); }}>i</button>
      <span role="tooltip" id={id} className={`info-tip${children ? " card" : ""}${wide ? " wide" : ""}`}>{children ?? text}</span>
    </span>
  );
}
