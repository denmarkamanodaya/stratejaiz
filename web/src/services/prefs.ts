// Appearance preferences (D-152): theme, motion, the first patch filter and Ask's read-aloud toggle
// (PQ Q5), saved per browser.
// The only place these keys touch localStorage; reads and writes never throw.
export type Theme = "system" | "dark" | "light";
export type Motion = "full" | "reduced";
export type PatchScope = "all" | "latest";
export interface Prefs { theme: Theme; motion: Motion; patchScope: PatchScope; readAloud: boolean }

const KEY = "stratejaiz.prefs.v1";
const osReduced = () => typeof window !== "undefined" && window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;

/** Saved preferences, or the defaults (System theme, motion from the OS, all data, read-aloud off). */
export function loadPrefs(): Prefs {
  const fallback: Prefs = { theme: "system", motion: osReduced() ? "reduced" : "full", patchScope: "all", readAloud: false };
  try {
    const raw = JSON.parse(localStorage.getItem(KEY) ?? "null") as Partial<Prefs> | null;
    if (!raw) return fallback;
    return {
      theme: raw.theme === "dark" || raw.theme === "light" ? raw.theme : "system",
      motion: raw.motion === "reduced" || raw.motion === "full" ? raw.motion : fallback.motion,
      patchScope: raw.patchScope === "latest" ? "latest" : "all",
      readAloud: raw.readAloud === true,
    };
  } catch { return fallback; }
}

/** Writes the root attributes the CSS reads: data-theme (absent = follow the OS) and data-motion. */
export function applyPrefs(p: Prefs): void {
  const root = document.documentElement;
  if (p.theme === "system") root.removeAttribute("data-theme"); else root.setAttribute("data-theme", p.theme);
  root.setAttribute("data-motion", p.motion);
}

/** Saves and applies; storage failures keep the change for this page only. */
export function savePrefs(p: Prefs): void {
  applyPrefs(p);
  try { localStorage.setItem(KEY, JSON.stringify(p)); } catch { /* storage unavailable */ }
}
