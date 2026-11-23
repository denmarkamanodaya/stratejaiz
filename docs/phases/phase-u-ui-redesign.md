# PU · Coach Board UI redesign

> **Status 2026-11-23: done.** The owner asked for the redesign to run locally straight away, so Claude
> built U1–U6 in one pass instead of the Junie split below (D-99). Deviations from the mock: darker
> light-theme accents for AA contrast, a "Threat zones" map toggle (no objectives layer in the API), no
> option "why" text until P9, and `Cache-Control: no-cache` on HTML. Added afterwards: Champions
> screen (D-100), team-by-champion records (D-101) and a cleanup pass (D-102). The app is desktop and
> laptop only (D-102), so U6's phone checks no longer apply. Later owner refinements: Scout became
> Orgs (D-103), Draft gained the opponent-and-patch step, playbook and live score (D-104), and the
> rail order is Champs, Orgs, Draft, Prep, Counter, Review. Then basis-only scoring (D-105), Draft Score
> picking with board tabs (D-106), the Draft legend (D-107), the Settings screen with quick-load lineups
> (D-108) and lane estimates with designed tooltip cards (D-109).

**Dates:** after the P8 click-through, before P10 (target Jan 2–7, in parallel with P9) ·
**Depends on:** P7 API, P8 screens (Match Prep, Draft Board D-96, Counters, Scouting) ·
**Design:** [`docs/design/coach-board-mock.html`](../design/coach-board-mock.html) (approved
2026-11-23, D-97). Open it in a browser; it is self-contained and uses sample numbers only.

## Goal

The working P8 screens show the right numbers, but at the same visual weight: about seven stacked
panels, a sentence for every stat, and an `(n …)` or `low data` chip on every line. A coach can't
see the answer to "what are our options now?" at a glance. PU rebuilds the **look and layout** to
the Coach Board concept. It does not change what the engine computes.

## Ground rules for every sub-phase

- **UI only.** No engine, schema or API change. Every number on screen comes from an existing
  field (see the field map below). If the concept shows something the API lacks, leave it out,
  or mark it as a P9 narration slot. Never invent text or numbers in the client (hard rule 3).
- **Keep behaviour.** Debounced recompute, abort of stale requests, the decision cache,
  localStorage setup (`stratejaiz.prep.v2`), the state override, exports, the Fearless locks and
  the D-96 live draft all keep working unchanged. Move code; don't rewrite logic.
- **Sample sizes stay visible** (hard rule 4). Every stat gets an `<N>` badge. A badge for n < 10
  is the dashed amber `⚠ n X` badge, and it never hides. The "Show sample sizes" switch hides only
  the normal badges.
- **Options, not orders** (hard rule 11): "Option 1", "pros chose", never "you should".
- Vanilla CSS with custom-property tokens, all fetches through `web/src/services/api.ts`,
  `import.meta.env.VITE_*` only (hard rule 6). No new npm dependency (D-12). Fonts load from
  Google Fonts with system fallbacks, so no package is added.
- Each sub-phase is one commit (or PR), and it is green on its own:
  `cd web && npm run build`, `uv run pytest`, `uv run ruff check .`, `uv run stratejaiz e2e --spawn`.
- Log the JetBrains work (WebStorm, Junie, AI Assistant) in `docs/jetbrains-log.md` after each
  sub-phase (hard rule 9).

## Field map: concept element to API field

| Concept element | Source (already in the API) |
|---|---|
| Win-chance bar | `Frame.wp.p`; tooltip text from `wp.basis` and `wp.n` |
| Map: our portrait markers, safe lines, jungler glow | `MapView` today (`Frame.ours[]`, `safe_line`, `enemy_jungler.zones`) |
| "Now" card sentence | Built client-side from a fixed template that fills in numbers: top `enemy_jungler.zones[0]`, lowest `gank_risk.p` lane, next marker from `buildMarkers()`. No free text. |
| Best moves (top 3) | `DecisionOut.options[]`: `action`, `dwp`, `ci90`, `n`, `share_of_similar_teams`, `wp_after` |
| Option "why" line in the concept | **Not in the API.** Show `wp_after` and the CI instead. Slot for P9 narration. |
| Pros' line chips | `DecisionOut.line.steps[]`: `t`, `action`, `n` |
| Lane tiles | `MatchPrepOut.lanes[]`: `ours`, `theirs`, `p_win`, `gd15`, `n`, `low_data` |
| Player rows (Lv, gold, items, next item, gank dot) | `Frame.ours[]`: `level`, `gold`, `inventory`, `next_item`, `gank_risk` |
| Their habits | `TimelineOut.enemy_expectations[]`: `first_r_s`, `first_roam_s`, `early_kills_per_game`, `player_n` |
| Timeline markers | `buildMarkers()` in `screens/MatchPrep.tsx` (objectives, spikes, decision points) |
| Draft grid, bans, comfort, pick options | `DraftBoardOut` (D-96, unchanged) |
| Counter cards | `CounterRow[]`: `p_win`, `ci80`, `gd15`, `n`, `core_path` |
| Scouting tiles | `ScoutReport.identity[0]`, `draft_priority`, `head_to_head` |

## Sub-phases

### U1 · Foundations: tokens, shell, icons, badges (about half a day)

**Files:** `styles/tokens.css`, `styles/app.css` (split as below), `App.tsx`, `components/Icons.tsx`,
new `components/ui/` (`N.tsx`, `Pill.tsx`, `ActionIcon.tsx`), new `components/shell/Rail.tsx`.

1. Replace the tokens with the concept's set: `--bg --panel --panel-2 --line --fg --muted --us
   --them --gold --good --warn --bad` plus the `-soft` variants, and `--f-display` (Barlow
   Condensed), `--f-body` (Inter), `--f-mono` (JetBrains Mono). Copy the dark-first values and the
   light override from the mock's `:root` blocks. Keep `--map-*` until U2 removes the schematic
   fallback.
   - Rename tokens with find-and-replace: `--ours` to `--us`, `--theirs` to `--them`, `--surface`
     to `--panel`.
   - Add the Google Fonts `<link>` to `web/index.html`.
2. Split `app.css` by area (`shell.css`, `prep.css`, `draft.css`, `screens.css`) and import them
   from `main.tsx`. Each file stays under about 300 lines.
3. **Shell:** a left icon rail (Prep, Draft, Counter, Scout, Review) replaces the top tab bar. It
   becomes a bottom bar under 640 px. Route on `location.hash` (`#prep`, `#draft`, `#counters`,
   `#scout`, `#review`) so a coach can bookmark a screen. Review shows a placeholder until PA
   lands.
4. **Topline:** screen title, "Show sample sizes" switch (persist it in localStorage inside
   try/catch), theme toggle (sets `data-theme`), Export. Export moves here from the verdict panel.
5. **UI icons:** inline SVG components for dragon, grubs, herald, baron, tower, reset, skirmish,
   ward, eye, lock, play, pause and chevron. Copy the paths from `ICON` in the mock. Add
   `ActionIcon({action})`, which maps `ACTION_LABEL` keys (`lib/format.ts`) to an icon.
6. **`<N n lowData />`:** one badge component used everywhere. It replaces every inline
   `(n {x})` and `<span className="chip low">`.

**Exit:** all screens render in the new shell in both themes; hash routing works on reload; build
green; no `(n ` text left in JSX (`grep -rn "(n {" web/src` is empty).

### U2 · Matchup strip and the Match Prep board (about 1 day)

**Files:** new `components/prep/MatchupStrip.tsx`, `EvalBar.tsx`, `NowCard.tsx`, `BestMoves.tsx`;
`components/MapView.tsx`, `components/Setup.tsx`, `components/Options.tsx` (becomes `BestMoves`),
`screens/MatchPrep.tsx`.

1. **MatchupStrip:** team names, side colour edges, 5 portraits each with a role label,
   "Game N · Bo5", and a lock badge with the Fearless count. It shows on every screen and lives
   in `App.tsx` above the views.
   - The selects in `Setup` move into an **Edit lineup** drawer that opens from the strip. Reuse
     `TeamSlots` as it is. The locked-champion disabling stays.
2. **Board grid:** `EvalBar | Map | Now + BestMoves` (columns `54px 1.25fr 1fr`). Under 1180 px,
   the options column drops below the map.
3. **EvalBar:** a vertical bar filled to `wp.p` with a dashed 50% line and the percentage on top.
   Its tooltip carries `wp.basis` and `n`.
4. **MapView restyle:** the minimap is dimmed (`saturate(.35) brightness(.55)`). Our markers become
   clipped champion portraits with a blue ring. The jungler zones become a red glow, with the top
   zone's % as a label. Safe lines become gold dashes. The checkbox row becomes three toggle
   buttons (`aria-pressed`). Keep the geometry code in `lib/map.ts` as it is.
5. **NowCard:** the clock plus one templated sentence (see the field map). The template lives in
   `lib/now.ts` as a pure function `nowSentence(frame, markers)`, and every number in it comes
   from its arguments.
6. **BestMoves:** ranked cards with rank, `ActionIcon`, label, `share_of_similar_teams`, a signed
   `dwp` and `<N>`. Rank 1 gets the gold highlight. The heading reads "Coming up at 6:00" before
   the first decision point and "Options at 14:00" after one. Pros' line becomes icon chips with
   `›` separators. The caveat line stays.
7. The verdict panel's lane chips move to U3; the override select moves to a small "State"
   control in the board header.

**Exit:** scrubbing updates the bar, map, Now card and options exactly as before (the same API
calls; check the Network tab). Override and export still work.

### U3 · Lanes, player rows, their habits (about half a day)

**Files:** new `components/prep/LaneTiles.tsx`, `PlayerRows.tsx`, `HabitList.tsx`; remove
`PlayerCards.tsx` and `EnemyCards.tsx` when their content has moved.

1. **LaneTiles:** 5 tiles, each with our portrait, role and their portrait, a blue-vs-red tug bar
   at `p_win`, the % in the winning colour, `GD15 ±x` and `<N>`. The tooltip shows `source`.
2. **PlayerRows:** one row per player: portrait, role, Lv and gold (`1.2k`), owned item icons, the
   next item with a dashed gold outline, and a gank-risk dot with Low/Med/High. Reuse the
   thresholds in `riskChip` (0.18 / 0.35).
   - Clicking a row opens the detail: gold scope, the next item's usual time, gank risk %, the
     safe-line sentence and the jungler line for JG. Each line keeps its `<N>`. Only one row is
     open at a time.
3. **HabitList:** one line per enemy, made of portrait, champion and role, the most useful habit,
   and the time with an eye icon. The most useful habit is the first of first roam, first
   ultimate or early kills that exists. Keep `<N>` on each line.
4. Layout is `PlayerRows 1.4fr | HabitList 1fr`, stacking under 1180 px.

**Exit:** every number the old cards showed is still reachable: in the row, the detail, or a
tooltip. Check this against a screenshot of the old screen.

### U4 · Timeline scrubber (about half a day)

**Files:** `components/TimelineTrack.tsx`, `prep.css`.

1. The scrubber is a sticky panel at the bottom of Match Prep. On phones it sits above the bottom
   rail.
2. Phase bands: Laning 0–14, Mid game 14–26, Late 26+. Use the existing `phase` boundaries, not
   new numbers.
3. Markers become icon buttons. Objectives use `ActionIcon`. Spikes use a small champion portrait
   with a blue or red border. Decision points are gold diamonds. Clicking a marker jumps the clock
   to it.
4. A round gold play button and a large clock. The line under the track shows the nearest
   marker's label, which replaces today's overlapping marker labels.
5. Keyboard: the range input keeps its `aria-valuetext`, and every marker button is focusable.

**Exit:** play, pause, drag and marker click all move the same `index` state; screen reader text
is unchanged.

### U5 · Secondary screens (about 1 day)

**Files:** `screens/DraftBoard.tsx` and `components/draft/*` (styling only), `screens/Counters.tsx`,
`screens/Scouting.tsx`, new `screens/Review.tsx` (placeholder).

1. **Draft Board:** keep every D-96 behaviour (20-slot draft, Finish game, locks, Send to Match
   Prep). Restyle only:
   - `SeriesGrid` shows locked portraits greyed with a diagonal strike, and empty future games as
     dashed slots.
   - Ban options become portrait cards with a gold priority meter and `<N>`.
   - Comfort picks become role rows of portrait pills with games played.
2. **Counters:** the role select becomes a segmented control and the enemy select a portrait
   picker. Results become ranked cards with portrait, name, `GD15`, `core_path`, a tug bar at
   `p_win`, the % and `<N>`. The `ci80` moves to the tooltip. Locked champions stay excluded.
3. **Scouting:** identity becomes stat tiles (GD@15, lead conversion, comeback rate, dragon share,
   grub share, blue/red WR), each with `<N>`. Draft priority becomes portrait pills with rate.
   Head-to-head becomes rows with a win-share bar. Roster moves into the strip's opponent side
   and a tooltip. Exports go to the topline.
4. **Review:** a drop zone placeholder with "Load a new game", wired by PA later.

**Exit:** each screen is reachable by hash; the D-96 click-through (draft game 1, finish, draft
game 2, send to Prep) passes again.

### U6 · Responsive, accessibility, proof (about half a day)

1. Check widths 1440, 1180, 860 and 400 px: no horizontal page scroll, the rail at the bottom on
   phones, the eval bar horizontal on phones (as in the mock).
2. Focus rings visible (gold outline). All toggles use `aria-pressed`, rows use
   `aria-expanded`, and `prefers-reduced-motion` turns off transitions. Contrast is at least
   4.5:1 for text in both themes. Check `--muted` on `--panel-2` in particular.
3. Run the full gate: `npm run build`, `uv run pytest`, `uv run ruff check .`,
   `uv run stratejaiz e2e --spawn`.
4. Chrome click-through with screenshots and a GIF (scrub, options, override, draft to Prep,
   counters, scouting) for the P10 video.
5. Update `STATUS.md`, `LEARNING.md` and `MEMORY.md`, plus the `docs/jetbrains-log.md` entries.

## Running each sub-phase in PyCharm / Junie

Give Junie one sub-phase at a time. A prompt that works:

> Read `CLAUDE.md`, `.junie/guidelines.md` and `docs/phases/phase-u-ui-redesign.md`. Implement
> sub-phase **U2** only, matching `docs/design/coach-board-mock.html`. UI only: no engine or API
> change, and keep all existing behaviour listed under "Ground rules". When done, run
> `cd web && npm run build` and `uv run stratejaiz e2e --spawn` and report both outputs.

Use the existing run configurations (`serve`, `pytest`) plus `npm run dev` in WebStorm to watch
the change live on :5173 with `VITE_API_URL=http://localhost:8000`. Review the diff in the IDE
before you commit, and run `git diff --cached --name-only` (hard rule 1).

## Exit criteria (whole phase)

- All screens match the Coach Board mock's layout and visual language in both themes.
- No behaviour regressions: e2e 19/19 green, and the D-96 draft flow and Match Prep scrub,
  override, options and export work in a Chrome click-through.
- Every displayed stat still shows its n; low-data results are flagged and never hidden.
- No new npm dependency; no engine diff (`git diff --stat engine/` is empty for PU commits).

## Risks

| Risk | Mitigation |
|---|---|
| Restyling the D-96 Draft Board breaks the live draft | U5 touches markup and CSS only; re-run the D-96 click-through before committing |
| The concept shows text the API doesn't have (option "why") | Left out until P9 narration; the field map marks every gap |
| Google Fonts unreachable at the venue | System fallback stacks are declared; the layout doesn't depend on font metrics |
| Hidden n badges conflict with hard rule 4 | Low-data badges never hide, and the switch is on by default |
| Time pressure before Jan 11 | Sub-phases ship independently; U1–U4 (Match Prep) are the priority, and U5 can slip to minimal restyling |
