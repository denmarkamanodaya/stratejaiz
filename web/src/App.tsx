import { useEffect, useState } from "react";
import { ImagesContext, imagesFrom } from "./components/Icons";
import type { SetupState } from "./components/Setup";
import { CountersScreen } from "./screens/Counters";
import { DraftBoardScreen } from "./screens/DraftBoard";
import { loadSetup, MatchPrepScreen } from "./screens/MatchPrep";
import { ScoutingScreen } from "./screens/Scouting";
import { ApiError, api, type Meta } from "./services/api";

const TABS = [["prep", "Match Prep"], ["draft", "Draft Board"], ["counters", "Counters"], ["scout", "Scouting"]] as const;
type Tab = (typeof TABS)[number][0];

export function App() {
  const [meta, setMeta] = useState<Meta | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [tab, setTab] = useState<Tab>("prep");
  const [setup, setSetup] = useState<SetupState | null>(null);

  useEffect(() => {
    const ctrl = new AbortController();
    api.meta(ctrl.signal)
      .then((m) => { setMeta(m); setSetup(loadSetup(m)); })
      .catch((e) => { if (!ctrl.signal.aborted) setError(e instanceof ApiError ? e.message : String(e)); });
    return () => ctrl.abort();
  }, []);

  return (
    <ImagesContext.Provider value={meta ? imagesFrom(meta) : { champions: {}, items: {}, minimap: "" }}>
    <div className="wrap">
      <div className="top">
        <h1>stratejaiz · {TABS.find(([k]) => k === tab)?.[1]}</h1>
        <nav className="tabs" role="tablist" aria-label="Screens">
          {TABS.map(([k, label]) => (
            <button key={k} className="tab" role="tab" aria-selected={tab === k} onClick={() => setTab(k)}>{label}</button>
          ))}
        </nav>
      </div>
      {error && <div className="error" role="alert">Could not reach the engine: {error}</div>}
      {!meta && !error && <div className="panel skeleton">Loading teams and champions…</div>}
      {meta && setup && tab === "prep" && <MatchPrepScreen meta={meta} setup={setup} onSetup={setSetup} />}
      {meta && setup && tab === "draft" && (
        <DraftBoardScreen meta={meta} setup={setup} onSetup={setSetup} onOpenPrep={() => setTab("prep")} />
      )}
      {meta && setup && tab === "counters" && <CountersScreen meta={meta} locked={setup.seriesPicks.flat()} />}
      {meta && setup && tab === "scout" && (
        <ScoutingScreen meta={meta} team={setup.theirTeam} onTeam={(t) => setSetup({ ...setup, theirTeam: t })} />
      )}
      <footer>
        Coaching tool built on pro match data: options with sample sizes, not orders. stratejaiz isn't endorsed by Riot Games
        and doesn't reflect the views or opinions of Riot Games or anyone officially involved in producing or managing Riot
        Games properties. Riot Games, and all associated properties are trademarks or registered trademarks of Riot Games, Inc.
      </footer>
    </div>
    </ImagesContext.Provider>
  );
}
