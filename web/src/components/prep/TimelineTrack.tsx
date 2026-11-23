import { clock } from "../../lib/format";
import { END_S, type Marker, nearestMarker, PHASES } from "../../lib/markers";
import { ChampImg } from "../Icons";
import { ActionIcon, Icon } from "../ui/Icon";

interface TrackProps { markers: Marker[]; index: number; playing: boolean; onIndex: (i: number) => void; onPlay: () => void }

const STEP_S = 30;

/** Sticky scrubber: phase bands, marker buttons (click to jump), play/pause and the big clock. */
export function TimelineTrack({ markers, index, playing, onIndex, onPlay }: TrackProps) {
  const t = index * STEP_S;
  const near = nearestMarker(markers, t);
  return (
    <section className="scrub" aria-label="Game timeline">
      <div className="scrub-top">
        <button className="play" type="button" onClick={onPlay} aria-label={playing ? "Pause timeline" : "Play timeline"}>
          <Icon name={playing ? "pause" : "play"} />
        </button>
        <div className="track">
          {markers.map((m, i) => (
            <button key={i} type="button" className={`ev ${m.kind}`} style={{ left: `${(m.t / END_S) * 100}%` }} title={m.label}
              aria-label={`${clock(m.t)} ${m.label}`} onClick={() => onIndex(Math.round(m.t / STEP_S))}>
              <span className="e">{m.kind === "obj" ? <ActionIcon action={m.objective ?? ""} /> : m.champion ? <ChampImg name={m.champion} /> : null}</span>
              <span className="stem" />
            </button>
          ))}
          <div className="phases">
            {PHASES.map((p, i) => <span key={p.label} className={`p${i}`} style={{ width: `${((p.to - p.from) / END_S) * 100}%` }} />)}
          </div>
          {PHASES.map((p) => <span key={p.label} className="phlbl" style={{ left: `${(p.from / END_S) * 100}%` }}>{p.label}</span>)}
          <input id="scrub" type="range" min={0} max={END_S / STEP_S} step={1} value={index} aria-label="Game clock, 30-second steps"
            aria-valuetext={clock(t)} onChange={(e) => onIndex(Number(e.target.value))} />
        </div>
        <span className="bigclock num">{clock(t)}</span>
      </div>
      <div className="tip" aria-live="polite">{near ? `${clock(near.t)} · ${near.label}` : "Drag the clock. Gold diamonds are decision points."}</div>
    </section>
  );
}
