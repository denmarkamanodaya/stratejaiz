import { useEffect, useState } from "react";
import { EMPTY_IMAGES, ImagesContext, imagesFrom } from "./components/Icons";
import type { SetupState } from "./components/Setup";
import { MatchupStrip } from "./components/shell/MatchupStrip";
import { Rail, type Screen, SCREENS } from "./components/shell/Rail";
import { Icon } from "./components/ui/Icon";
import { prepExportParams } from "./lib/exports";
import { ChampionsScreen } from "./screens/Champions";
import { DraftBoardScreen } from "./screens/DraftBoard";
import { PrepHeader } from "./components/plan/PrepHeader";
import { LEGENDS, LegendDrawer } from "./components/shell/LegendDrawer";
import { loadSetup, MatchPrepScreen, saveSetup } from "./screens/MatchPrep";
import { ReviewScreen } from "./screens/Review";
import { SettingsScreen } from "./screens/Settings";
import { OrgsScreen } from "./screens/Orgs";
import { ApiError, api, type Meta } from "./services/api";

const SHOW_N_KEY = "stratejaiz.showN";
/** Screens without the matchup strip: Champions and Orgs cover all pro play; Draft sets the
 * matchup itself in its own first step (D-104). */
const SCREENS_WITHOUT_STRIP = new Set<Screen>(["champions", "orgs", "draft", "settings"]);

const LEGACY: Record<string, Screen> = { scout: "orgs", counters: "champions" }; // old bookmarks keep working (D-112)

/** Screen from the URL hash; the first rail icon (Champions) when there is none. */
const screenFromHash = (): Screen => {
  const raw = window.location.hash.slice(1);
  const h = LEGACY[raw] ?? raw;
  return (SCREENS.find((s) => s.key === h)?.key ?? SCREENS[0].key) as Screen;
};

function readShowN(): boolean {
  try { return localStorage.getItem(SHOW_N_KEY) !== "0"; } catch { return true; }
}

/** Shell: icon rail, topline (sample-size switch, theme, export), matchup strip and the current screen. */
export function App() {
  const [meta, setMeta] = useState<Meta | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [screen, setScreen] = useState<Screen>(screenFromHash);
  const [setup, setSetup] = useState<SetupState | null>(null);
  const [showN, setShowN] = useState(readShowN);
  const [editMatchup, setEditMatchup] = useState(false);
  const [legendOpen, setLegendOpen] = useState(false);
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
    const onHash = () => setScreen(screenFromHash());
    window.addEventListener("hashchange", onHash);
    return () => window.removeEventListener("hashchange", onHash);
  }, []);

  useEffect(() => {
    document.body.classList.toggle("hide-n", !showN);
    try { localStorage.setItem(SHOW_N_KEY, showN ? "1" : "0"); } catch { /* storage unavailable */ }
  }, [showN]);

  const toggleTheme = () => {
    const root = document.documentElement;
    const dark = root.dataset.theme ? root.dataset.theme === "dark" : !window.matchMedia("(prefers-color-scheme: light)").matches;
    root.dataset.theme = dark ? "light" : "dark";
  };
  const title = SCREENS.find((s) => s.key === screen)?.title ?? "";
  const exports = !setup ? [] : screen === "prep" ? [{ label: "Export", href: api.exportUrl("prep", "md", prepExportParams(setup)), file: "match-prep.md" }]
    : screen === "orgs" ? [{ label: "Export .md", href: api.exportUrl("scout", "md", { team: setup.orgTeam }), file: "org.md" },
      { label: "Export .csv", href: api.exportUrl("scout", "csv", { team: setup.orgTeam }), file: "org.csv" }] : [];

  return (
    <ImagesContext.Provider value={meta ? imagesFrom(meta) : EMPTY_IMAGES}>
      <div className="app">
        <Rail current={screen} />
        <main className={screen === "prep" ? "wide" : undefined}>
          <div className="topline">
            {screen === "prep" && meta && setup
              ? <PrepHeader meta={meta} setup={setup} editing={editMatchup} onEdit={() => setEditMatchup(!editMatchup)} />
              : <h1>{title}</h1>}
            <span className="grow" />
            <label className="switch" htmlFor="showN">
              <input type="checkbox" id="showN" checked={showN} onChange={(e) => setShowN(e.target.checked)} /> Show sample sizes
            </label>
            {LEGENDS[screen] && <button className="iconbtn" type="button" onClick={() => setLegendOpen(true)} aria-haspopup="dialog"><Icon name="help" />Legend</button>}
            <button className="iconbtn" type="button" onClick={toggleTheme}><Icon name="sun" />Theme</button>
            {exports.map((x) => <a key={x.label} className="iconbtn" href={x.href} download={x.file}><Icon name="download" />{x.label}</a>)}
          </div>
          {error && <div className="error" role="alert">Could not reach the engine: {error}</div>}
          {!meta && !error && <div className="panel skeleton">Loading teams and champions…</div>}
          {meta && setup && !SCREENS_WITHOUT_STRIP.has(screen) && (screen !== "prep" || editMatchup) && <MatchupStrip meta={meta} setup={setup} onSetup={setSetup} />}
          {meta && setup && screen === "prep" && <MatchPrepScreen meta={meta} setup={setup} />}
          {meta && setup && screen === "draft" && (
            <DraftBoardScreen meta={meta} setup={setup} onSetup={setSetup} onOpenPrep={() => { window.location.hash = "prep"; }} />
          )}
          {meta && setup && screen === "orgs" && (
            <OrgsScreen meta={meta} team={setup.orgTeam || setup.theirTeam} locked={setup.seriesPicks.flat()}
              isOpponent={setup.theirTeam === (setup.orgTeam || setup.theirTeam)}
              onTeam={(t) => setSetup({ ...setup, orgTeam: t })}
              onSetOpponent={(t) => setSetup({ ...setup, theirTeam: t })} />
          )}
          {meta && screen === "champions" && <ChampionsScreen meta={meta} locked={setup?.seriesPicks.flat() ?? []} />}
          {screen === "review" && <ReviewScreen />}
          {meta && setup && screen === "settings" && <SettingsScreen meta={meta} team={setup.theirTeam} setup={setup} />}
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
