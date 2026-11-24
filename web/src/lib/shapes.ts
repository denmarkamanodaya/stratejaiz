// Console shapes (D-154): the cut-corner box and the diamond pin, as SVG paths. Pure.

/** A box with its top-right corner cut at 45°, the same notch as the primary buttons. */
export function chamferBox(x: number, y: number, w: number, h: number, cut = 10): string {
  const c = Math.min(cut, w / 2, h / 2);
  return `M${x},${y} H${x + w - c} L${x + w},${y + c} V${y + h} H${x} Z`;
}

/** A diamond centred on (cx, cy) with half-diagonal r: the pin shape in charts. */
export function diamond(cx: number, cy: number, r: number): string {
  return `M${cx},${cy - r} L${cx + r},${cy} L${cx},${cy + r} L${cx - r},${cy} Z`;
}
