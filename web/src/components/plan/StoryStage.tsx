// Play the plan v2 (D-133, docs/design/play-the-plan-v2-mock.html): power tug-of-war on top, our
// champions | the map | their champions, a one-line caption under the map. The story clock comes
// from MatchRoom (30 s steps, holds on beats); useGlide eases between steps so nothing jumps.
import { useEffect, useMemo, useRef, useState } from "react";
import type { Frame, GamePlan, Vision } from "../../services/api";
import { clock, pct } from "../../lib/format";
import type { MapGeometry, Pt } from "../../lib/map";
import { pointAtDepth } from "../../lib/map";
import { captionOf, momentum, moveOf, pitOf } from "../../lib/story";
import { eventsBetween, positionsAt, powerAt, type StoryFrames } from "../../lib/storyFrames";
import { MapView } from "../MapView";
import { N } from "../ui/N";
import { ChampionRail } from "./story/ChampionRail";
import { DecisionPanel, OptionArrows, topOptions } from "./story/DecisionPanel";
import { StoryFx } from "./StoryFx";
import { type Cause, PowerBar } from "./story/PowerBar";
import { type Chip, type ObjClock, StoryMap } from "./story/StoryMap";
import { useGlide } from "./story/useGlide";

interface Hex { x: number; y: number; n: number; share: number }

interface StoryStageProps {
  plan: GamePlan; story: StoryFrames | null; frame: Frame; t: number; beatI: number | null; showCaption: boolean;
  geometry: MapGeometry; side: "blue" | "red"; threats: Hex[]; scenario: string; loading: boolean;
  onScenario: (key: string) => void; onBeat: (i: number) => void; onClose: () => void;
  /** Decision moments (D-140, Match V2 only): pause on decisions with the options panel. */
  decisions?: boolean; onContinue?: () => void;
  /** The scrubber, rendered inline under the stage on the V2 page (D-141). */
  track?: React.ReactNode;
  /** Their control-ward habits (D-115), shown as an optional map layer (D-148). */
  vision?: Vision | null;
}

const LAYERS = { jungler: true, safe: false, threat: false };
const CHIP_MS = 1800;
const GLOW_MS = 1200;
const STEP_S = 30;
const LANE = { top: "top", mid: "mid", bot: "bot" } as const;

/** Play the plan: the game told with the map, the champions and the power bar. */
export function StoryStage({ plan, story, frame, t, beatI, showCaption, geometry: g, side, threats, scenario, loading, onScenario, onBeat, onClose, decisions = false, onContinue, track, vision = null }: StoryStageProps) {
  const [wardMode, setWardMode] = useState<"off" | "heat" | "diff">("off");
  const shown = useGlide(t);
  const [follow, setFollow] = useState<string | null>(null);
  const [chips, setChips] = useState<Chip[]>([]);
  const [causes, setCauses] = useState<Cause[]>([]);
  const [glow, setGlow] = useState<Set<string>>(new Set());
  const prev = useRef(t);
  const seq = useRef(0);
  const theirSide = side === "blue" ? "red" : "blue";

  // Items completing and spikes landing on one forward 30 s step of the story clock (not on a scrub
  // or a beat jump): chips on tokens, glows, power causes.
  useEffect(() => {
    const t0 = prev.current;
    prev.current = t;
    if (!story || t - t0 !== STEP_S) return;
    const ev = eventsBetween(story, t0, t);
    if (!ev.length) return;
    const fresh = ev.map((e) => ({ id: ++seq.current, key: e.key, text: e.text }));
    setChips((c) => [...c, ...fresh].slice(-8));
    const spikes = ev.filter((e) => e.spike).map((e) => ({ id: ++seq.current, team: e.team, text: `${e.champion}: ${e.text}` }));
    if (spikes.length) setCauses((c) => [...c, ...spikes].slice(-4));
    setGlow((s) => new Set([...s, ...ev.map((e) => e.key)]));
    const ids = new Set([...fresh.map((f) => f.id), ...spikes.map((s) => s.id)]);
    const keys = ev.map((e) => e.key);
    window.setTimeout(() => { setChips((c) => c.filter((x) => !ids.has(x.id))); setCauses((c) => c.filter((x) => !ids.has(x.id))); }, CHIP_MS);
    window.setTimeout(() => setGlow((s) => { const n = new Set(s); keys.forEach((k) => n.delete(k)); return n; }), GLOW_MS);
  }, [t, story]);

  const beat = beatI !== null ? plan.story[beatI] ?? null : null;
  // Decision mode: the beat's phase holds the options; `pick` previews one (reset per beat).
  const decision = decisions && showCaption && beat?.kind === "decision" ? plan.phases.find((p) => p.key === beat.phase) ?? null : null;
  const [pick, setPick] = useState<string>("");
  useEffect(() => setPick(decision?.options[0]?.action ?? ""), [beatI, decision?.key]);
  const picked = decision ? decision.options.find((o) => o.action === pick) ?? decision.options[0] ?? null : null;
  const cap = beat && showCaption ? captionOf(beat, plan.phases) : null;
  const wp = momentum(plan.phases).filter((m) => m.t <= shown).pop()?.wp ?? plan.estimate.start_wp;
  const positions = useMemo(() => (story ? positionsAt(story, shown, side, g) : new Map()), [story, shown, side, g]);
  const power = story ? powerAt(story, shown) : null;

  const lanePt = (lane: string | null | undefined, s: "blue" | "red"): Pt | null =>
    lane && lane in LANE ? pointAtDepth(g.lanes[lane as keyof typeof LANE], 0.45, s, g.diagonal).p : null;
  // The beat's focus point for the spotlight; following a champion overrides it.
  const focus = useMemo((): { p: Pt; r: number } | null => {
    if (follow) { const p = positions.get(follow); return p ? { p: p.p, r: 2300 } : null; }
    if (!beat || !showCaption || decision) return null;
    if ((beat.kind === "decision" || beat.kind === "line") && beat.action) { const m = moveOf(beat.action, g, side); return m ? { p: m.to, r: 2900 } : null; }
    if (beat.kind === "objective" || beat.kind === "baron") { const pit = beat.kind === "baron" ? "baron" : pitOf(beat.objective); return pit ? { p: g.pits[pit], r: 2600 } : null; }
    if (beat.kind === "gank" || beat.kind === "drop") { const p = lanePt(beat.lane, beat.kind === "gank" ? side : theirSide); return p ? { p, r: 2800 } : null; }
    if (beat.kind === "spike" && beat.role && beat.team) { const p = positions.get(`${beat.team}:${beat.role}`); return p ? { p: p.p, r: 2300 } : null; }
    return null;
  }, [follow, beat, showCaption, positions, g, side]);

  // Next objective window per pit, coloured by who usually takes it first.
  const clocks = useMemo((): ObjClock[] => {
    const out: ObjClock[] = [];
    for (const pit of ["dragon", "baron"] as const) {
      const next = plan.story.find((b) => b.t >= shown && ((b.kind === "objective" && pitOf(b.objective) === pit) || (b.kind === "baron" && pit === "baron")));
      if (next) out.push({ pit, at: next.t, label: next.kind === "baron" ? "Baron" : next.objective === "dragon" ? "Dragon" : "Herald", theirs: (next.kind === "baron" ? next.p : next.their_first_rate) != null && (next.kind === "baron" ? next.p! : next.their_first_rate!) >= 0.5 });
    }
    return out;
  }, [plan.story, shown]);

  const gank = useMemo(() => {
    if (!beat || beat.kind !== "gank" || !showCaption) return null;
    const jg = positions.get("theirs:jungle");
    const to = lanePt(beat.lane, side);
    return jg && to ? { from: jg.p, to } : null;
  }, [beat, showCaption, positions]);

  const atEnd = shown >= 2100 - 1 && !decision;
  const phaseKey = (plan.phases.find((p) => shown >= p.from_s && shown < p.to_s) ?? plan.phases[plan.phases.length - 1]!).key;
  const lastPower = story?.power[story.power.length - 1];
  const lateGap = lastPower ? lastPower.ours.gold - lastPower.theirs.gold : null;
  const strip = decisions ? (decision ? (
        <section className="dm-banner" aria-live="polite">
          <span className="dm-ring" aria-hidden="true" />
          <div><span className="kicker">Decision · {clock(beat!.t)} · {decision.name} · paused</span>
            <h3>{topOptions(decision).length} ways to play the next 3 minutes</h3>
            <span className="meta">Pick an option to preview it. Continue plays on along the best line.</span></div>
          {onContinue && <button type="button" className="dm-go" onClick={onContinue}>Continue ▶</button>}
        </section>
      ) : atEnd ? (
        <section className="dm-banner quiet tone-gold" aria-live="polite">
          <span className="num dm-t">{clock(shown)}</span>
          <div><span className="kicker">If the plan plays out</span>
            <h3>{pct(wp, 1)} win chance for {plan.our_team.name} (assumes each move lands).{" "}
              {lateGap != null && Math.abs(lateGap) >= 150 ? (lateGap < 0
                ? `Watch out: their comp usually out-scales ours by ~${(Math.abs(lateGap) / 1000).toFixed(1)}k gold late, so close the game before it drags.`
                : `Our comp usually out-scales theirs by ~${(lateGap / 1000).toFixed(1)}k gold late, so a long game favours us.`) : "Both comps usually stay even in gold late."}</h3></div>
        </section>
      ) : (
        <section className={`dm-banner quiet tone-${cap?.tone ?? "fg"}`} aria-live="polite">
          <span className="num dm-t">{cap ? clock(beat!.t) : clock(shown)}</span>
          <div>{cap ? <><span className="kicker">{cap.head}</span><h3>{cap.text} {cap.n != null && <N n={cap.n} lowData={cap.lowData} />}</h3></>
            : <><span className="kicker">Play the plan</span><h3>Press play. Play pauses at each decision so you can compare the options.</h3></>}</div>
        </section>
      )) : null;
  // Map as tall as the hero rails (D-141): measure the left rail and size the map square to it.
  const railRef = useRef<HTMLDivElement>(null);
  const [railH, setRailH] = useState<number | null>(null);
  useEffect(() => {
    if (!decisions || !railRef.current) return;
    const ro = new ResizeObserver(([e]) => setRailH(e ? Math.round(e.contentRect.height) : null));
    ro.observe(railRef.current);
    return () => ro.disconnect();
  }, [decisions, story]);
  const ours = story?.players.filter((p) => p.team === "ours") ?? [];
  const theirs = story?.players.filter((p) => p.team === "theirs") ?? [];
  const toggle = (k: string) => setFollow((f) => (f === k ? null : k));
  return (
    <section className="panel story2" aria-label="Play the plan">
      <div className="ph"><h2>Play the plan</h2>
        <span className="meta">Space plays · ← → steps · click a champion to follow</span>
        <div className="st-whatif" role="group" aria-label="What if">
          {plan.scenarios.map((s) => (
            <button key={s.key} type="button" aria-pressed={s.key === scenario} onClick={() => onScenario(s.key)}>{s.label}</button>
          ))}
          {loading && <span className="st-faint">updating…</span>}
        </div>
        <button type="button" className="tog" onClick={onClose}>Close</button>
      </div>
      {power && (
        <PowerBar planFirst={decisions} share={power.share} win={picked ? picked.wp_after : wp} ours={power.ours} theirs={power.theirs} causes={causes}
          usName={plan.our_team.name} themName={plan.their_team.name} />
      )}
      <div className={`s2-grid${decision ? " decide" : ""}`}>
        <div ref={railRef} className="s2-railwrap"><ChampionRail team="ours" name={plan.our_team.name} players={ours} foes={theirs} t={shown} follow={follow} glow={glow} onFollow={toggle} /></div>
        <div className="s2-map">
          <div className="story-map mapwrap" style={decisions && railH ? { width: railH - 30, height: railH - 30, maxWidth: "100%" } : undefined}>
            <MapView geometry={g} frame={frame} side={side} layers={LAYERS} threats={threats} showOurs={false}
              wards={wardMode !== "off" && vision ? (() => { const vp = vision.phases.find((p) => p.phase === phaseKey); return vp ? { hexes: vp.hexes, gaps: vp.gaps, mode: wardMode } : null; })() : null}>
              <StoryFx beat={showCaption && !decision ? beat : null} geometry={g} side={side} />
              {story && <StoryMap story={story} g={g} t={shown} positions={positions} follow={follow} glow={glow} chips={chips}
                focus={focus} clocks={clocks} gank={gank} onFollow={toggle} />}
              {decision && <OptionArrows phase={decision} pick={picked?.action ?? ""} g={g} side={side} jungler={positions.get("theirs:jungle")?.p ?? null} />}
            </MapView>
            <span className="story-clock num">{clock(shown)}</span>
          </div>
          {!decisions && <div className={`s2-cap tone-${cap?.tone ?? "fg"}`} aria-live="polite">
            {cap ? <><span className="num">{clock(beat!.t)}</span><b>{cap.text}</b>{cap.n != null && <N n={cap.n} lowData={cap.lowData} />}
              <button type="button" className="st-link" onClick={() => beatI !== null && onBeat(beatI)} title={cap.detail || undefined}>{cap.head}</button></>
              : <span className="meta">Press play. Each champion sits where its fights usually happen; items, levels and power follow the clock.</span>}
          </div>}
          {vision && (
            <div className="s2-wards" role="group" aria-label="Their wards">
              <span className="kicker">Their wards</span>
              {([["off", "Off"], ["heat", "Where"], ["diff", "vs league"]] as const).map(([k, l]) => (
                <button key={k} type="button" aria-pressed={wardMode === k} onClick={() => setWardMode(k)}>{l}</button>
              ))}
              {wardMode !== "off" && <span className="meta">{wardMode === "heat" ? "Yellow: where they place control wards this phase." : "Red: more than the league · blue: less."} Dashed circles: spots the league wards and they rarely do.</span>}
            </div>
          )}
          <div className="s2-legend">
            <span><i className="us" />us</span><span><i className="them" />them</span><span><i className="gold" />win chance</span>
            <span>glow = power spike</span><span>red haze = their jungler</span><span>ring = objective timer</span><span>dashed = low data (n &lt; 10)</span>
            {decision && <span>gold arrow = selected option · grey = other options · red dashed = their likely reply</span>}
          </div>
        </div>
        {decision ? <DecisionPanel phase={decision} pick={picked?.action ?? ""} onPick={setPick} />
          : <ChampionRail team="theirs" name={plan.their_team.name} players={theirs} foes={ours} t={shown} follow={follow} glow={glow} onFollow={toggle} />}
      </div>
      {strip}
      {track && <div className="s2-track">{track}</div>}
    </section>
  );
}
