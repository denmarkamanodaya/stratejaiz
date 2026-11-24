import { useEffect, useState } from "react";
import { EMPTY_IMAGES, ImagesContext, imagesFrom } from "./components/Icons";
import type { SetupState } from "./components/Setup";
import { Rail, type Screen, SCREENS } from "./components/shell/Rail";
import { ChampionsScreen } from "./screens/Champions";
import { loadSetup, saveSetup } from "./screens/GamePlan";
import { SettingsScreen } from "./screens/Settings";
import { StratejaizScreen } from "./screens/Stratejaiz";
import { StratejaizDraftScreen } from "./screens/StratejaizDraft";
import { StratejaizPlanScreen } from "./screens/StratejaizPlan";
import { OrgsScreen } from "./screens/Orgs";
import { ApiError, api, type Meta } from "./services/api";
import { applyPrefs, loadPrefs } from "./services/prefs";

applyPrefs(loadPrefs()); // theme and motion before the first paint (D-152)

/** Old bookmarks keep working (D-112, D-123, D-143): each old screen lands on its new home. */
const LEGACY: Record<string, Screen> = {
  match: "stratejaiz", match2: "stratejaiz", opponent: "stratejaiz", draft: "stratejaiz", prep: "stratejaiz", review: "stratejaiz",
  teams: "orgs", scout: "orgs", counters: "champions",
};

interface Route { screen: Screen; open: boolean; plan: boolean }

/** Route from the URL hash (`#stratejaiz`, `#stratejaiz/open`, `#champions` …); Stratejaiz when there is none. */
const routeFromHash = (): Route => {
  const [head = "", sub] = window.location.hash.slice(1).split("/");
  const screen = (LEGACY[head] ?? SCREENS.find((s) => s.key === head)?.key ?? "stratejaiz") as Screen;
  const flow = screen === "stratejaiz";
  return { screen, open: flow && sub === "open", plan: flow && sub === "plan" };
};

/** Shell (D-143): icon rail, then the current screen. */
export function App() {
  const [meta, setMeta] = useState<Meta | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [route, setRoute] = useState<Route>(routeFromHash);
  const [setup, setSetup] = useState<SetupState | null>(null);
  const screen = route.screen;

  useEffect(() => {
    const ctrl = new AbortController();
    api.meta(ctrl.signal)
      .then((m) => { setMeta(m); setSetup(loadSetup(m)); })
      .catch((e) => { if (!ctrl.signal.aborted) setError(e instanceof ApiError ? e.message : String(e)); });
    return () => ctrl.abort();
  }, []);

  useEffect(() => { if (setup) saveSetup(setup); }, [setup]);

  useEffect(() => {
    const onHash = () => setRoute(routeFromHash());
    window.addEventListener("hashchange", onHash);
    return () => window.removeEventListener("hashchange", onHash);
  }, []);

  // "Scout in Stratejaiz" from Champions or Orgs: make them the opponent and open the scouting flow.
  const scout = (team: string) => {
    if (!setup) return;
    setSetup({ ...setup, theirTeam: team, orgTeam: team });
    window.location.hash = "stratejaiz";
  };

  return (
    <ImagesContext.Provider value={meta ? imagesFrom(meta) : EMPTY_IMAGES}>
      <div className="app">
        <Rail current={screen} />
        <main className="wide">
          <div className="screen">
            {error && <div className="error" role="alert">Could not reach the engine: {error}</div>}
            {!meta && !error && <div className="panel skeleton">Loading teams and champions…</div>}
            {meta && setup && screen === "stratejaiz" && !route.open && !route.plan && <StratejaizScreen meta={meta} setup={setup} onSetup={setSetup} />}
            {meta && setup && screen === "stratejaiz" && route.open && <div key="open" className="slide-back"><StratejaizDraftScreen meta={meta} setup={setup} onSetup={setSetup} /></div>}
            {meta && setup && screen === "stratejaiz" && route.plan && <div key="plan" className="slide-in"><StratejaizPlanScreen meta={meta} setup={setup} onSetup={setSetup} /></div>}
            {meta && setup && screen === "orgs" && (
              <OrgsScreen meta={meta} team={setup.orgTeam || setup.theirTeam} locked={setup.seriesPicks.flat()}
                onTeam={(t) => setSetup({ ...setup, orgTeam: t })} onScout={scout} />
            )}
            {meta && screen === "champions" && <ChampionsScreen meta={meta} locked={setup?.seriesPicks.flat() ?? []} />}
            {meta && setup && screen === "settings" && <SettingsScreen meta={meta} team={setup.theirTeam} setup={setup} />}
          </div>
          <footer>
            Coaching tool built on pro match data: options with sample sizes, not orders. stratejaiz isn't endorsed by Riot Games
            and doesn't reflect the views or opinions of Riot Games or anyone officially involved in producing or managing Riot
            Games properties. Riot Games, and all associated properties are trademarks or registered trademarks of Riot Games, Inc.
          </footer>
        </main>
      </div>
    </ImagesContext.Provider>
  );
}
