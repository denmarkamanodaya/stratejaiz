import { useCallback, useEffect, useMemo, useState } from "react";
import { AskDrawer } from "./components/ask/AskDrawer";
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
import { assignRoles, picksOf } from "./lib/draft";
import { ApiError, api, type AskContext, type Meta } from "./services/api";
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

/** Ask context (PQ Q4) from the current setup: team ids, side, the draft's picks, the analysed patch
 *  (only when it was run for this opponent) and the screen; plus chip labels for the drawer. */
function askContextOf(meta: Meta | null, setup: SetupState | null, screen: string): { context: AskContext; chips: string[] } {
  if (!meta || !setup) return { context: { screen }, chips: [] };
  const name = (id: string) => String(meta.teams.find((t) => String(t.team_id) === id)?.name ?? id);
  const ours = assignRoles(picksOf(setup.draft, "ours"), meta.champions);
  const theirs = assignRoles(picksOf(setup.draft, "theirs"), meta.champions);
  const patch = setup.draftScope && setup.draftScope.team === setup.theirTeam ? setup.draftScope.patch : null;
  const context: AskContext = { side: setup.side, patch, ours, theirs, screen };
  if (setup.ourTeam) context.our_team = setup.ourTeam;
  if (setup.theirTeam) context.their_team = setup.theirTeam;
  const chips = [
    setup.ourTeam && `Us · ${name(setup.ourTeam)}`,
    setup.theirTeam && `Them · ${name(setup.theirTeam)}`,
    `${setup.side === "blue" ? "Blue" : "Red"} side`,
    `Patch · ${patch ?? "all"}`,
    ours.length + theirs.length > 0 && `Picks · ${ours.length + theirs.length} of 10`,
  ].filter((c): c is string => Boolean(c));
  return { context, chips };
}

const isTyping = (t: EventTarget | null) =>
  t instanceof HTMLElement && (t.isContentEditable || ["INPUT", "TEXTAREA", "SELECT"].includes(t.tagName));

/** Shell (D-143): icon rail, then the current screen; the Ask drawer opens from the rail or "/". */
export function App() {
  const [meta, setMeta] = useState<Meta | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [route, setRoute] = useState<Route>(routeFromHash);
  const [setup, setSetup] = useState<SetupState | null>(null);
  const [askOpen, setAskOpen] = useState(false);
  const screen = route.screen;
  const screenKey = window.location.hash.slice(1) || screen;
  const ask = useMemo(() => askContextOf(meta, setup, screenKey), [meta, setup, screenKey]);
  const closeAsk = useCallback(() => setAskOpen(false), []);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key !== "/" || e.metaKey || e.ctrlKey || e.altKey || isTyping(e.target)) return;
      e.preventDefault();
      setAskOpen(true);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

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
        <Rail current={screen} onAsk={() => setAskOpen((o) => !o)} askOpen={askOpen} />
        <AskDrawer open={askOpen} onClose={closeAsk} context={ask.context} chips={ask.chips} />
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
