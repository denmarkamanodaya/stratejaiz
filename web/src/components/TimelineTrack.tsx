import { clock } from "../lib/format";

export interface Marker { t: number; kind: "th" | "us" | "obj" | "dec"; label: string }

interface TrackProps {
  markers: Marker[];
  index: number;
  playing: boolean;
  onIndex: (i: number) => void;
  onPlay: () => void;
}

const END_S = 2100;

/** Event track with spike, objective and decision markers, plus the 30-second scrubber. */
export function TimelineTrack({ markers, index, playing, onIndex, onPlay }: TrackProps) {
  const t = index * 30;
  // Only the single nearest marker shows its label, so labels never overlap.
  const nearest = markers.reduce<number | null>((best, m, i) => {
    if (Math.abs(m.t - t) >= 36) return best;
    return best === null || Math.abs(m.t - t) < Math.abs(markers[best]!.t - t) ? i : best;
  }, null);
  return (
    <section className="panel">
      <h2>Timeline</h2>
      <div className="track">
        <div className="axis" />
        {markers.map((m, i) => (
          <div key={i} className={`mk ${m.kind}${i === nearest ? " near" : ""}`} style={{ left: `${(m.t / END_S) * 100}%` }} title={m.label}>
            <i /><span>{m.label}</span>
          </div>
        ))}
      </div>
      <div className="scrub">
        <button className="primary" type="button" onClick={onPlay} aria-label={playing ? "Pause timeline" : "Play timeline"}>{playing ? "Pause" : "Play"}</button>
        <label htmlFor="scrub" className="meta">Scrub</label>
        <input id="scrub" type="range" min={0} max={70} step={1} value={index} aria-label="Game clock, 30-second steps"
          aria-valuetext={clock(t)} onChange={(e) => onIndex(Number(e.target.value))} />
        <span className="clock num">{clock(t)}</span>
      </div>
    </section>
  );
}
