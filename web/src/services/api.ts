// The only module that calls fetch (CLAUDE.md rule 6). Shapes come from the generated OpenAPI types.
import type { components } from "../generated/api";

export type S = components["schemas"];
export type Meta = S["MetaOut"];
export type MatchRequest = S["MatchRequest"];
export type TimelineRequest = S["TimelineRequest"];
export type Timeline = S["TimelineOut"];
export type Frame = S["Frame"];
export type MatchPrep = S["MatchPrepOut"];
export type Decision = S["DecisionOut"];
export type GamePlan = S["GamePlanOut"];
export type Vision = S["VisionOut"];
export type DraftShift = S["DraftShiftOut"];
export type Dragons = S["DragonsOut"];
export type Fights = S["FightsOut"];
export type Duels = S["DuelsOut"];
export type InsightsOut = S["InsightsOut"];
export type Insight = S["Insight"];
export type ChampionLab = S["ChampionLabOut"];
export type PickBuild = S["PickBuild"];
export type DraftStory = S["DraftStoryOut"];
export type DraftInsight = S["DraftInsight"];
export type GamePlanRequest = S["GamePlanRequest"];
export type CounterRow = S["CounterRow"];
export type Pick = S["Pick"];
export type Role = Pick["role"];

export type ChampionStats = S["ChampionStatsOut"];
export type Org = S["OrgOut"];
export type SettingsOut = S["SettingsOut"];
export type SettingsIO = S["SettingsIO"];
export type Lineup = S["LineupOut"];
export type UsagePreview = S["PreviewOut"];
export type Playbook = S["PlaybookOut"];
export type DraftScore = S["DraftScoreOut"];
export type MatchupDetail = S["MatchupDetailOut"];
export type ChampionRow = S["ChampionRow"];
export type ChampionTeams = S["ChampionTeamsOut"];
export type TeamChampionRow = S["TeamChampionRow"];
export type DraftBoard = S["DraftBoardOut"];
export type BanOption = S["BanOption"];
export type PickOption = S["PickOption"];
export type AskRequest = S["AskRequest"];
export type AskContext = S["AskContext"];
export type AskOut = S["AskOut"];
export type AskPart = S["AskPart"];


export class ApiError extends Error {
  constructor(readonly status: number, readonly code: string, message: string) {
    super(message);
  }
}

const BASE = import.meta.env.VITE_API_URL ?? "";

async function request<T>(method: "GET" | "POST" | "PUT", path: string, body?: unknown, signal?: AbortSignal): Promise<T> {
  const init: RequestInit = { method, credentials: "same-origin" };
  if (signal) init.signal = signal;
  if (body !== undefined) {
    init.headers = { "Content-Type": "application/json" };
    init.body = JSON.stringify(body);
  }
  const res = await fetch(BASE + path, init);
  if (res.status === 401) {
    window.location.assign("/login");
    throw new ApiError(401, "UNAUTHORIZED", "log in first");
  }
  if (!res.ok) {
    let code = "HTTP_" + res.status;
    let message = res.statusText;
    try {
      const env = (await res.json()) as { error?: { code: string; message: string } };
      if (env.error) ({ code, message } = env.error);
    } catch {
      // body was not the JSON envelope; keep the status text
    }
    throw new ApiError(res.status, code, message);
  }
  return (await res.json()) as T;
}

export const api = {
  meta: (signal?: AbortSignal) => request<Meta>("GET", "/v1/meta", undefined, signal),
  settings: (signal?: AbortSignal) => request<SettingsOut>("GET", "/v1/settings", undefined, signal),
  saveSettings: (body: SettingsIO) => request<SettingsOut>("PUT", "/v1/settings", body),
  resetSettings: () => request<SettingsOut>("POST", "/v1/settings/reset", {}),
  previewSettings: (body: S["PreviewRequest"], signal?: AbortSignal) => request<UsagePreview>("POST", "/v1/settings/preview", body, signal),
  lineup: (team: string, patch: string | null, exclude: string[], signal?: AbortSignal, rank: "usage" | "played" = "usage") => {
    const q: Record<string, string> = { team, exclude: exclude.join(","), rank };
    if (patch) q.patch = patch;
    return request<Lineup>("GET", `/v1/draft/lineup?${new URLSearchParams(q).toString()}`, undefined, signal);
  },
  draftShift: (team: string, signal?: AbortSignal) =>
    request<DraftShift>("GET", `/v1/draft/shift/${encodeURIComponent(team)}`, undefined, signal),
  playbook: (team: string, patch: string | null, signal?: AbortSignal) =>
    request<Playbook>("GET", `/v1/draft/playbook?${new URLSearchParams(patch ? { team, patch } : { team }).toString()}`, undefined, signal),
  draftScore: (body: S["DraftScoreRequest"], signal?: AbortSignal) => request<DraftScore>("POST", "/v1/draft/score", body, signal),
  org: (teamId: string, patch: string | null, signal?: AbortSignal) =>
    request<Org>("GET", `/v1/orgs/${encodeURIComponent(teamId)}${patch ? `?${new URLSearchParams({ patch }).toString()}` : ""}`, undefined, signal),
  orgMatchup: (teamId: string, oppId: string, patch: string | null, signal?: AbortSignal) =>
    request<MatchupDetail>("GET", `/v1/orgs/${encodeURIComponent(teamId)}/h2h/${encodeURIComponent(oppId)}${patch ? `?${new URLSearchParams({ patch }).toString()}` : ""}`, undefined, signal),
  championTeams: (champion: string, patch: string | null, signal?: AbortSignal) =>
    request<ChampionTeams>("GET", `/v1/champions/${encodeURIComponent(champion)}/teams${patch ? `?${new URLSearchParams({ patch }).toString()}` : ""}`, undefined, signal),
  champions: (patch: string | null, signal?: AbortSignal) =>
    request<ChampionStats>("GET", `/v1/champions${patch ? `?${new URLSearchParams({ patch }).toString()}` : ""}`, undefined, signal),
  prep: (body: MatchRequest, signal?: AbortSignal) => request<MatchPrep>("POST", "/v1/match/prep", body, signal),
  insights: (body: S["InsightsRequest"], signal?: AbortSignal) => request<InsightsOut>("POST", "/v1/insights", body, signal),
  lab: (champion: string, role: string, vs: string | null, signal?: AbortSignal) =>
    request<ChampionLab>("GET", `/v1/champions/${encodeURIComponent(champion)}/lab?${new URLSearchParams(vs ? { role, vs } : { role }).toString()}`, undefined, signal),
  draftCoach: (body: S["CoachRequest"], signal?: AbortSignal) => request<S["CoachOut"]>("POST", "/v1/draft/coach", body, signal),
  teamScorecard: (team: string, signal?: AbortSignal) =>
    request<S["ScorecardOut"]>("GET", `/v1/teams/${encodeURIComponent(team)}/scorecard`, undefined, signal),
  draftStory: (body: S["DraftStoryRequest"], signal?: AbortSignal) => request<DraftStory>("POST", "/v1/draft/story", body, signal),
  builds: (body: S["BuildsRequest"], signal?: AbortSignal) => request<S["BuildsOut"]>("POST", "/v1/champions/builds", body, signal),
  players: (body: S["DuelsRequest"], signal?: AbortSignal) => request<Duels>("POST", "/v1/match/players", body, signal),
  fights: (team: string, side: "blue" | "red", signal?: AbortSignal) =>
    request<Fights>("GET", `/v1/fights/${encodeURIComponent(team)}?side=${side}`, undefined, signal),
  dragons: (team: string, side: "blue" | "red", signal?: AbortSignal) =>
    request<Dragons>("GET", `/v1/dragons/${encodeURIComponent(team)}?side=${side}`, undefined, signal),
  vision: (team: string, side: "blue" | "red", signal?: AbortSignal) =>
    request<Vision>("GET", `/v1/vision/${encodeURIComponent(team)}?side=${side}`, undefined, signal),
  plan: (body: GamePlanRequest, signal?: AbortSignal) => request<GamePlan>("POST", "/v1/match/plan", body, signal),
  winPaths: (body: S["MatchRequest"], signal?: AbortSignal) =>
    request<S["WinPathsOut"]>("POST", "/v1/match/win-paths", body, signal),
  teamChanges: (team: string, signal?: AbortSignal) =>
    request<S["ChangesOut"]>("GET", `/v1/teams/${encodeURIComponent(team)}/changes`, undefined, signal),
  storyFrames: (body: S["MatchRequest"], signal?: AbortSignal) =>
    request<S["StoryFramesOut"]>("POST", "/v1/match/story-frames", body, signal),
  timeline: (body: TimelineRequest, signal?: AbortSignal) =>
    request<Timeline>("POST", "/v1/match/timeline", body, signal),
  decision: (body: TimelineRequest & { t: number }, signal?: AbortSignal) =>
    request<Decision>("POST", "/v1/match/decision", body, signal),
  counter: (body: S["CounterRequest"], signal?: AbortSignal) =>
    request<CounterRow[]>("POST", "/v1/counter", body, signal),
  counterInto: (body: S["StrongIntoRequest"], signal?: AbortSignal) =>
    request<CounterRow[]>("POST", "/v1/counter/into", body, signal),
  draftBoard: (body: S["DraftRequest"], signal?: AbortSignal) =>
    request<DraftBoard>("POST", "/v1/draft/board", body, signal),
  ask: (body: AskRequest, signal?: AbortSignal) => request<AskOut>("POST", "/v1/ask", body, signal),
  exportUrl: (kind: "prep" | "scout" | "draft", fmt: "md" | "csv", params: Record<string, string>) =>
    `${BASE}/v1/export/${kind}.${fmt}?${new URLSearchParams(params).toString()}`,
};
