import { useEffect, useState } from "react";
import { EMPTY_IMAGES, ImagesContext, imagesFrom } from "./components/Icons";
import type { SetupState } from "./components/Setup";
import { MatchBar } from "./components/shell/MatchBar";
import { Rail, type Screen, SCREENS } from "./components/shell/Rail";
import { ChampionsScreen } from "./screens/Champions";
import { LEGENDS, LegendDrawer } from "./components/shell/LegendDrawer";
import { loadSetup, MatchRoomScreen, saveSetup } from "./screens/MatchRoom";
import { SettingsScreen } from "./screens/Settings";
import { MatchV2Screen } from "./screens/MatchV2";
import { MatchV2OpenScreen } from "./screens/MatchV2Open";
import { MatchV2PlanScreen } from "./screens/MatchV2Plan";
import { OrgsScreen } from "./screens/Orgs";
import { ApiError, api, type Meta } from "./services/api";

const SHOW_N_KEY = "stratejaiz.showN";
type Zone = "scout" | "draft" | "plan";

/** Old bookmarks keep working (D-112, D-123): each old screen lands on its new home. */
const LEGACY: Record<string, { screen: Screen; zone?: Zone; post?: boolean }> = {
  opponent: { screen: "match", zone: "scout" }, draft: { screen: "match", zone: "draft" }, prep: { screen: "match", zone: "plan" },
  review: { screen: "match", post: true }, orgs: { screen: "teams" }, scout: { screen: "teams" }, counters: { screen: "champions" },
};

interface Route { screen: Screen; zone: Zone | null; post: boolean; open: boolean; plan: boolean }

/** Route from the URL hash (`#match`, `#match/post`, `#champions` …); the Match room when there is none. */
const routeFromHash = (): Route => {
  const [head = "", sub] = window.location.hash.slice(1).split("/");
  const legacy = LEGACY[head];
  if (legacy) return { screen: legacy.screen, zone: legacy.zone ?? null, post: legacy.post ?? false, open: false, plan: false };
  const screen = (SCREENS.find((s) => s.key === head)?.key ?? "match") as Screen;
  return { screen, zone: null, post: screen === "match" && sub === "post", open: screen === "match2" && sub === "open", plan: screen === "match2" && sub === "plan" };
};

function readShowN(): boolean {
  try { return localStorage.getItem(SHOW_N_KEY) !== "0"; } catch { return true; }
}

/** Shell (D-123): icon rail, the Match Bar on every screen, then the current screen. */
export function App() {
  const [meta, setMeta] = useState<Meta | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [route, setRoute] = useState<Route>(routeFromHash);
  const [setup, setSetup] = useState<SetupState | null>(null);
  const [showN, setShowN] = useState(readShowN);
  const [legendOpen, setLegendOpen] = useState(false);
  const screen = route.screen;
  useEffect(() => setLegendOpen(false), [screen]);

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

  useEffect(() => {
    document.body.classList.toggle("hide-n", !showN);
    try { localStorage.setItem(SHOW_N_KEY, showN ? "1" : "0"); } catch { /* storage unavailable */ }
  }, [showN]);

  const setMode = (m: "pre" | "post") => { window.location.hash = m === "post" ? "match/post" : "match"; };
  const setOpponent = (team: string) => {
    if (!setup) return;
    setSetup({ ...setup, theirTeam: team, orgTeam: team });
    window.location.hash = "match";
  };

  return (
    <ImagesContext.Provider value={meta ? imagesFrom(meta) : EMPTY_IMAGES}>
      <div className="app">
        <Rail current={screen} />
        <main className="wide">
          {meta && setup && screen !== "match2" && (
            <MatchBar meta={meta} setup={setup} onSetup={setSetup} showN={showN} onShowN={setShowN}
              onLegend={LEGENDS[screen] ? () => setLegendOpen(true) : null} />
          )}
          <div className="screen">
            {error && <div className="error" role="alert">Could not reach the engine: {error}</div>}
            {!meta && !error && <div className="panel skeleton">Loading teams and champions…</div>}
            {meta && setup && screen === "match" && (
              <MatchRoomScreen meta={meta} setup={setup} onSetup={setSetup} mode={route.post ? "post" : "pre"} onMode={setMode} zone={route.zone} />
            )}
            {meta && setup && screen === "match2" && !route.open && !route.plan && <MatchV2Screen meta={meta} setup={setup} onSetup={setSetup} />}
            {meta && setup && screen === "match2" && route.open && <div key="open" className="slide-back"><MatchV2OpenScreen meta={meta} setup={setup} onSetup={setSetup} /></div>}
            {meta && setup && screen === "match2" && route.plan && <div key="plan" className="slide-in"><MatchV2PlanScreen meta={meta} setup={setup} onSetup={setSetup} /></div>}
            {meta && setup && screen === "teams" && (
              <OrgsScreen meta={meta} team={setup.orgTeam || setup.theirTeam} locked={setup.seriesPicks.flat()}
                isOpponent={setup.theirTeam === (setup.orgTeam || setup.theirTeam)}
                onTeam={(t) => setSetup({ ...setup, orgTeam: t })}
                onSetOpponent={setOpponent} />
            )}
            {meta && screen === "champions" && <ChampionsScreen meta={meta} locked={setup?.seriesPicks.flat() ?? []} onSetOpponent={setOpponent} />}
            {meta && setup && screen === "settings" && <SettingsScreen meta={meta} team={setup.theirTeam} setup={setup} />}
          </div>
          <footer>
            Coaching tool built on pro match data: options with sample sizes, not orders. stratejaiz isn't endorsed by Riot Games
            and doesn't reflect the views or opinions of Riot Games or anyone officially involved in producing or managing Riot
            Games properties. Riot Games, and all associated properties are trademarks or registered trademarks of Riot Games, Inc.
          </footer>
          <LegendDrawer screen={screen} open={legendOpen} onClose={() => setLegendOpen(false)} />
        </main>
      </div>
    </ImagesContext.Provider>
  );
}
