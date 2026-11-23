# P8 · SPA (complete product flow)

**Dates:** mock approved by Dec 30; build Jan 2–5 · **Depends on:** P7

## Goal

A complete, coherent product, not a technical proof of concept. Design is one of five equally
weighted judging criteria (`docs/05-rules-and-judging.md`). The look stays plain (tokens, boxes,
tables), but the flow is finished. The centre of the product is the **scrub timeline**
(`docs/06-scrub-timeline.md`): everything on screen is computed for the chosen matchup and minute.

## Approved design

The owner approved the Match Prep scrub-timeline mock on 2026-11-21 ("the same exact interface once
implemented"): [`docs/design/match-prep-mock.html`](../design/match-prep-mock.html), also at
https://claude.ai/artifact/EV9GfsHmo2EQZGv4DA4wxC. Build to match it: layout, panels, map
layers, scrubber, event track, options and wording. Real engine data replaces its synthetic
numbers. The draft board still needs a static mock approved before it is built (around Dec 28–30).

## Stack

React 19 + Vite + TypeScript strict; vanilla CSS with tokens in `web/src/styles/tokens.css` (light
theme first); `web/src/services/api.ts` is the only `fetch` caller; types from
`web/src/generated/api.ts`; env `VITE_API_URL`. The map is a hand-drawn SVG from the shared zone
JSON; no chart or map library.

## Match Prep layout (main screen)

```
┌ Setup ───────────────────────────────────────────────────────────────────────┐
│ Our team [C9 Kia ▾]  TOP[▾] JG[▾] MID[▾] BOT[▾] SUP[▾]   Patch [16.10–16.17]  │
│ Opponent [Team ▾]    TOP[▾] JG[▾] MID[▾] BOT[▾] SUP[▾]   Game in series [2]   │
├ Verdict: WP 54% (48–60) · we out-scale after ~24:00 · fight windows 14–17, 24+ ┤
├ Map (schematic SVG)            ┬ Our players at 03:00 ────────────────────────┤
│  lanes, river, quadrants       │ TOP Champion A · Lv 3 · 1,180 g              │
│  ● our players (typical pos.)  │   Items: Doran's Blade, Health Potion (82%)  │
│  ┄ safe lines per lane         │   Safe line: past river ↑ 72% of deaths (n58)│
│  ▒ enemy jungler likelihood    │   Gank risk next 60 s: 31% (n41)             │
│  ░ threat zones (toggle)       │ JG … MID … BOT … SUP …                       │
│                                ├ Enemy at 03:00 ──────────────────────────────┤
│                                │ JG likely top side (64%) · MID roams ~6:30    │
├ Event track ───────────────────┴──────────────────────────────────────────────┤
│ ▲grubs 6:00  ◆their Lv6 ~6:20  ◇our item spike ~11:40  ★decision 9:00 …        │
│ 0:00 ──────●──────────────────────────────────────────────────────── 35:00 ▶ │
├ Options at 09:00 (decision point) ────────────────────────────────────────────┤
│ 1. Bot plates → dragon  ΔWP +4.1% (n212)   2. Grubs ΔWP +2.0% (n96)   3. …     │
│ [State override: gold diff ±, objective lost/taken, death in lane …]  [Export] │
└───────────────────────────────────────────────────────────────────────────────┘
```

## Other screens (secondary, same data)

| Screen | Inputs | Shows |
|---|---|---|
| Draft Board (Fearless) | Series games 1–5: picks/bans per side; our team, opponent | Locked champions greyed out; ban and pick suggestions; opponent's remaining comfort picks; "send to Match Prep" |
| Counter Picker | Role, enemy champion, patch window | Ranked counters with n, interval, `low data` flags, core items, lane plan |
| Scouting | Opponent team | Dossier + export (Markdown/CSV) |

The Item Clock and State Explorer screens from rev 1 are now inside the scrub timeline (player
cards and state overrides).

## Ad-hoc ingest and review (PA)

- **Upload:** a drop zone for one `.jsonl.zst` series file, plus a **"Load a new game"** button that
  ingests a held-out series. Progress, then a summary of what changed: games added, Fearless locks
  for the next game, dossier deltas.
- **Review mode** on the same scrub-timeline layout, switched by a Plan / Review toggle:
  - WP curve on the event track;
  - turning-point markers;
  - player cards show ahead/behind vs expected items and levels, and safe-line breaches;
  - a "Next game" button opens Match Prep for game N+1 with the locks applied.
- **Data health** panel: calibration on new games, new-patch flag, drift, low-n list.
- **Turnaround mode** (third toggle, shown after a loss; `docs/08-turnaround.md`):
  - "Why we lost" (top 3 causes with ΔWP);
  - "What they did" (confirmations and surprises);
  - "What to change" (draft, early game, players, decision points, with DR ΔWP and n);
  - **Apply to Match Prep** loads the revised plan into the scrub timeline for the next game, with changed items highlighted.

## Behaviour

- **Scrubbing** (drag, arrow keys ±30 s, play at 1 min/s) reads frames already in memory; no request.
- Setup changes wait 150 ms (debounce), then request new frames; an `AbortController` cancels the previous request.
- Landing near a decision point fetches its options once and caches them.
- Loading, empty and error states on every data box; `low data` badges visible.
- Prep and draft state are saved to `localStorage` and downloadable as JSON (a coach keeps plans per opponent).
- Options and guidance are phrased as evidence with n, never orders (D-33).
- The footer carries the Riot boilerplate (D-32). Riot assets are allowed (D-44): champion and item
  icons from Data Dragon may sit inside the approved layout (setup slots, player and enemy cards)
  without changing it. The map stays the approved schematic.
- Keyboard accessible: the scrubber is a labelled range input; markers have text labels.
- Built with WebStorm (or PyCharm Pro). At least one component (e.g. the event track) is built as a logged Junie task.

## Exit criteria

- `tsc --noEmit` and `vite build` green.
- Scrubbing 0:00 → 35:00 updates the map, player cards and enemy cards at every 30 s step, with no request and no visible lag.
- Changing one enemy champion recomputes frames in under 0.5 s end to end.
- All screens driven in a real browser against the live API; light-theme screenshots saved for the README.
- End to end: draft → Match Prep scrub → decision options → export works.
