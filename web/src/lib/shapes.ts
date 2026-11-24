// Console shapes (D-154): the cut-corner box and the octagon gauge track, as SVG paths. Pure.

/** A box with its top-right corner cut at 45°, the same notch as the primary buttons. */
export function chamferBox(x: number, y: number, w: number, h: number, cut = 10): string {
  const c = Math.min(cut, w / 2, h / 2);
  return `M${x},${y} H${x + w - c} L${x + w},${y + c} V${y + h} H${x} Z`;
}

/** A diamond centred on (cx, cy) with half-diagonal r: the pin shape in charts. */
export function diamond(cx: number, cy: number, r: number): string {
  return `M${cx},${cy - r} L${cx + r},${cy} L${cx},${cy + r} L${cx - r},${cy} Z`;
}

/** An octagon track inside a size×size square, starting top centre and running clockwise, so a
 *  dash offset fills it like a gauge. `cut` is the corner bevel. */
export function octagonTrack(size: number, inset: number, cut: number): string {
  const a = inset, b = size - inset, m = size / 2;
  return `M${m},${a} H${b - cut} L${b},${a + cut} V${b - cut} L${b - cut},${b} H${a + cut} L${a},${b - cut} V${a + cut} L${a + cut},${a} H${m}`;
}
