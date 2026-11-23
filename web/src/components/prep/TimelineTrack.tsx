import { clock } from "../../lib/format";
import { clusterMarkers, END_S, type Marker, nearestMarker, PHASES } from "../../lib/markers";
import { ChampImg } from "../Icons";
import { ActionIcon, Icon } from "../ui/Icon";

interface TrackProps {
  markers: Marker[]; index: number; playing: boolean; onIndex: (i: number) => void; onPlay: () => void;
  /** Drawn above the track (the Play momentum ribbon, D-111). */
  top?: React.ReactNode;
  /** Extra controls after the clock (Prev / Next / speed). */
  controls?: React.ReactNode;
  /** Replaces the marker tip line (the current story beat). */
  tip?: React.ReactNode;
}

const STEP_S = 30;

/** Sticky scrubber: phase bands, marker buttons (click to jump), play/pause and the big clock. */
export function TimelineTrack({ markers, index, playing, onIndex, onPlay, top, controls, tip }: TrackProps) {
  const t = index * STEP_S;
  const near = nearestMarker(markers, t);
  // Decision points keep their own row on the track; spikes and objectives cluster in the row above.
  const decisions = markers.filter((m) => m.kind === "dec");
  const clusters = clusterMarkers(markers.filter((m) => m.kind !== "dec"));
  return (
    <section className="scrub" aria-label="Game timeline">
      {top}
      <div className="scrub-top">
        <button className="play" type="button" onClick={onPlay} aria-label={playing ? "Pause timeline" : "Play timeline"}>
          <Icon name={playing ? "pause" : "play"} />
        </button>
        <div className="track" style={{ "--extra-rows": 1 } as React.CSSProperties}>
          {decisions.map((m) => (
            <button key={`d-${m.t}`} type="button" className="ev dec" title={m.label} aria-label={`${clock(m.t)} ${m.label}`}
              style={{ left: `${(m.t / END_S) * 100}%`, "--row": 0 } as React.CSSProperties} onClick={() => onIndex(Math.round(m.t / STEP_S))}>
              <span className="e" /><span className="stem" />
            </button>
          ))}
          {clusters.map(({ first, members }) => {
            const label = members.map((m) => `${clock(m.t)} ${m.label}`).join("\n");
            return (
              <button key={`c-${first.t}-${first.label}`} type="button" className={`ev ${first.kind}`} title={label} aria-label={label}
                style={{ left: `${(first.t / END_S) * 100}%`, "--row": 1 } as React.CSSProperties} onClick={() => onIndex(Math.round(first.t / STEP_S))}>
                <span className="e">{first.kind === "obj" ? <ActionIcon action={first.objective ?? ""} /> : first.champion ? <ChampImg name={first.champion} /> : null}</span>
                {members.length > 1 && <span className="more">+{members.length - 1}</span>}
                <span className="stem" />
              </button>
            );
          })}
          <div className="phases">
            {PHASES.map((p, i) => <span key={p.label} className={`p${i}`} style={{ width: `${((p.to - p.from) / END_S) * 100}%` }} />)}
          </div>
          {PHASES.map((p) => <span key={p.label} className="phlbl" style={{ left: `${(p.from / END_S) * 100}%` }}>{p.label}</span>)}
          <input id="scrub" type="range" min={0} max={END_S / STEP_S} step={1} value={index} aria-label="Game clock, 30-second steps"
            aria-valuetext={clock(t)} onChange={(e) => onIndex(Number(e.target.value))} />
        </div>
        <span className="bigclock num">{clock(t)}</span>
        {controls}
      </div>
      <div className="tip" aria-live="polite">{tip ?? (near ? `${clock(near.t)} · ${near.label}` : "Drag the clock. Gold diamonds are decision points.")}</div>
    </section>
  );
}
