// The engine's formulas re-done in the browser for the Settings formula library (D-152) and the
// story chart. Pure; each one names the engine function it mirrors. Screens show engine numbers.

export const logit = (p: number): number => { const q = Math.min(Math.max(p, 1e-6), 1 - 1e-6); return Math.log(q / (1 - q)); };
export const sigmoid = (x: number): number => 1 / (1 + Math.exp(-x));
export const Z95 = 1.959964;

/** Usage score 0–100 (advise/usage.py): shrunk win rate blended with volume. */
export function usageScore(games: number, wins: number, base: number, u: { weight_win_rate: number; prior_games: number; games_cap: number }) {
  const shrunk = games + u.prior_games ? (wins + u.prior_games * base) / (games + u.prior_games) : base;
  const volume = Math.min(games, u.games_cap) / u.games_cap;
  return { shrunk, volume, score: 100 * (u.weight_win_rate * shrunk + (1 - u.weight_win_rate) * volume) };
}

/** Lane estimate (advise/lane_estimate.py blend): matchup evidence over the form prior.
 *  The basis is n + W (W capped), and with no evidence at all the matchup value stands. */
export function laneEstimate(n: number, pMatch: number, prior: number, formOurs: number, formTheirs: number, cap: number) {
  const w = Math.min(formOurs, formTheirs, cap);
  return { w, p: n + w ? (n * pMatch + w * prior) / (n + w) : pMatch, counted: n + w >= 10 };
}

/** The lane with the side taken out (advise/draft_chance.py, D-156): 50% = an even lane on
 *  either side. `pEven` is the side's neutral lane (σ of the M2 intercept for blue, 1 − it for red). */
export const fairLane = (p: number, pEven: number): number => sigmoid(logit(p) - logit(pEven));

/** A rate pulled toward the mean by K pseudo-games (advise/certainty.py shrink). */
export const shrink = (wins: number, games: number, mean: number, k: number): number => (wins + k * mean) / (games + k);

/** Beta-prior strength by the method of moments, clamped 2..400 (advise/certainty.py eb_strength). */
export function ebStrength(mean: number, variance: number, meanInvGames: number) {
  const tau2 = variance - mean * (1 - mean) * meanInvGames;
  return { tau2, k: tau2 <= 0 ? 400 : Math.max(2, Math.min(400, (mean * (1 - mean)) / tau2 - 1)) };
}

/** Team-strength start (advise/team_start.py): log-odds terms; side only when records are off. */
export function teamStart(pSide: number, rateUs: number, leagueUs: number, rateThem: number, leagueThem: number, useRecords: boolean) {
  const side = logit(pSide);
  const us = useRecords ? logit(rateUs) - logit(leagueUs) : 0;
  const them = useRecords ? logit(1 - rateThem) - logit(1 - leagueThem) : 0;
  return { side, us, them, start: sigmoid(side + us + them) };
}

/** Linked-teams gate (advise/team_start.py coverage). */
export const linked = (shared: number, h2h: number, minShared: number, useRecords: boolean): boolean => useRecords && (shared >= minShared || h2h > 0);

/** Draft win chance (advise/draft_chance.py, D-156): the side counts once (in `start`); each
 *  counted lane adds a fifth of its log-odds edge over the side's neutral lane, so a favoured
 *  pick never lowers the chance. Uncounted lanes add nothing. */
export function draftWinChance(start: number, lanes: readonly { p: number; counted: boolean }[], pEven: number) {
  const x = logit(start) + lanes.reduce((a, l) => a + (l.counted ? (logit(l.p) - logit(pEven)) / 5 : 0), 0);
  const chance = sigmoid(x);
  return { edge: chance - start, chance };
}

/** Expected win chance after their answer: share-weighted, shares rescaled to the answers shown. */
export function expectedAfter(answers: readonly { p: number; wp: number }[]) {
  const sum = answers.reduce((a, r) => a + r.p, 0);
  return { sum, expected: sum ? answers.reduce((a, r) => a + r.p * r.wp, 0) / sum : null };
}

export const RISE_S = 90; // a move's effect drawn over 90 s after its decision time
const smooth = (u: number) => u * u * (3 - 2 * u);

/** Win chance at clock `s` on the smoothed story curve: flat between moves, an S-rise over RISE_S. */
export function curveAt(steps: readonly { t: number; wp: number }[], s: number): number {
  let wp = steps[0]?.wp ?? 0.5;
  for (let i = 1; i < steps.length; i++) {
    const st = steps[i]!;
    if (s < st.t) break;
    wp = wp + (st.wp - wp) * smooth(Math.min(1, (s - st.t) / RISE_S));
  }
  return wp;
}

/** 95% Wilson interval for wins out of n (advise/certainty.py wilson). */
export function wilson(wins: number, n: number, z = Z95): [number, number] {
  if (!n) return [0, 1];
  const p = wins / n, d = 1 + (z * z) / n;
  const c = (p + (z * z) / (2 * n)) / d;
  const h = (z * Math.sqrt((p * (1 - p)) / n + (z * z) / (4 * n * n))) / d;
  return [c - h, c + h];
}

/** Distance from the baseline to the near edge of the interval; 0 when it crosses (certain_gap). */
export const certainGap = (lo: number, hi: number, base: number): number => (lo > base ? lo - base : hi < base ? base - hi : 0);

/** Benjamini-Hochberg threshold for the card ranked k of m at rate q. */
export const bhThreshold = (k: number, m: number, q: number): number => (k / m) * q;
