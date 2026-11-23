import type { Frame, GamePlan } from "../../services/api";
import { ACTION_LABEL, clock, pct, signedPct } from "../../lib/format";
import type { MapGeometry } from "../../lib/map";
import { phaseGoal } from "../../lib/plan";
import { captionOf, momentum } from "../../lib/story";
import { MapView } from "../MapView";
import { Portrait } from "../Icons";
import { N } from "../ui/N";
import { StoryFx } from "./StoryFx";

interface Hex { x: number; y: number; n: number; share: number }

interface StoryStageProps {
  plan: GamePlan; frame: Frame; t: number; beatI: number | null; showCaption: boolean;
  geometry: MapGeometry; side: "blue" | "red"; threats: Hex[];
  onBeat: (i: number) => void; onClose: () => void;
}

const LAYERS = { jungler: true, safe: false, threat: true };

/** Play the plan (D-111, docs/design/game-plan-play-mock.html): animated map, caption card, phase card and beat list. */
export function StoryStage({ plan, frame, t, beatI, showCaption, geometry, side, threats, onBeat, onClose }: StoryStageProps) {
  const beats = plan.story;
  const beat = beatI !== null ? beats[beatI] ?? null : null;
  const phase = plan.phases.find((p) => t >= p.from_s && t < p.to_s) ?? plan.phases[plan.phases.length - 1]!;
  const cap = beat && showCaption ? captionOf(beat, plan.phases) : null;
  const wp = momentum(plan.phases).filter((m) => m.t <= t).pop()?.wp ?? plan.estimate.start_wp;
  const minute = plan.spike_curve.find((c) => c.minute === Math.min(35, Math.floor(t / 60)));
  const diff = minute ? minute.ours - minute.theirs : 0;
  const spikes = beats.filter((b, i) => b.kind === "spike" && beatI !== null && i <= beatI).slice(-4);
  const best = phase.options[0];
  return (
    <section className="panel story" aria-label="Play the plan">
      <div className="ph"><h2>Play the plan</h2>
        <span className="meta">Space plays · ← → steps · click a beat to jump</span>
        <button type="button" className="tog" onClick={onClose}>Close</button>
      </div>
      <div className="story-grid">
        <div className="story-map mapwrap">
          <MapView geometry={geometry} frame={frame} side={side} layers={LAYERS} threats={threats} showOurs={false}>
            <StoryFx beat={showCaption ? beat : null} geometry={geometry} side={side} />
          </MapView>
          <span className="story-chip">{phase.name}</span>
          <span className="story-clock num">{clock(t)}</span>
          <div className="story-badges">
            {spikes.map((b) => (
              <span key={`${b.t}-${b.champion}`} className="story-badge">
                <Portrait name={b.champion ?? ""} side={b.team === "ours" ? "us" : "them"} size={24} />
                <span className={b.team === "ours" ? "us-c" : "them-c"}>{b.team === "ours" ? "Our" : "Their"} {b.champion}</span>
              </span>
            ))}
          </div>
          {cap && (
            <div key={`${beat!.kind}-${beat!.t}`} className={`story-cap tone-${cap.tone}`} aria-live="polite">
              <span className="lbl">{clock(beat!.t)} · {cap.head}</span>
              <b>{cap.text} {cap.n != null && <N n={cap.n} lowData={cap.lowData} />}</b>
              {cap.detail && <span className="meta">{cap.detail}</span>}
            </div>
          )}
        </div>
        <div className="story-side">
          <div className="story-phase">
            <div className="ph"><h2>{phase.name}</h2><span className="meta num">{clock(phase.from_s)}–{phase.key === "late" ? "end" : clock(phase.to_s)}</span></div>
            <span className="lbl">Goal</span>
            <span className="gp-goal">{phaseGoal(phase)}</span>
            {best && (
              <div className="gp-best">
                <span />
                <div><span className="lbl">Best option at {clock(phase.decision_s)}</span><b>{ACTION_LABEL[best.action] ?? best.action}</b></div>
                <span className={`dwp ${best.dwp >= 0 ? "pos" : "neg"}`}>{signedPct(best.dwp)}<small><N n={best.n} lowData={best.n < 30} /></small></span>
              </div>
            )}
            <div className="story-stakes">
              <div><span className="lbl">Win chance on the plan</span><b className="num">{pct(wp, 1)}</b><span className="meta">if each move succeeds</span></div>
              <div><span className="lbl">Stronger right now</span><b className={diff > 0 ? "us-c" : diff < 0 ? "them-c" : ""}>{diff > 0 ? "Us" : diff < 0 ? "Them" : "Even"}</b>
                <span className="meta">{minute ? `spikes reached at ${minute.minute} min: ${minute.ours} vs ${minute.theirs}` : "no spike data"}</span></div>
            </div>
          </div>
          <div className="story-beats" role="list">
            {beats.map((b, i) => (
              <button key={`${b.kind}-${b.t}-${i}`} type="button" role="listitem" onClick={() => onBeat(i)}
                className={`story-beat${i === beatI ? " now" : ""}${beatI !== null && i < beatI ? " done" : ""}`}>
                <span className="num">{clock(b.t)}</span><span className={`bdot k-${b.kind}${b.team ? ` ${b.team}` : ""}`} />
                <span>{captionOf(b, plan.phases).head}{b.kind === "spike" ? `: ${b.champion}` : b.action ? `: ${ACTION_LABEL[b.action] ?? b.action}` : ""}</span>
              </button>
            ))}
          </div>
        </div>
      </div>
    </section>
  );
}
