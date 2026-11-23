import type { GameDraft } from "../lib/draft";
import { Portrait } from "./Icons";
import type { Meta, Pick } from "../services/api";
import { ROLE_LABEL, ROLES } from "../lib/format";

export interface SetupState {
  ourTeam: string;
  theirTeam: string;
  side: "blue" | "red";
  gameNumber: number;
  ours: Pick[];
  theirs: Pick[];
  seriesPicks: string[][];
  /** Finished games of the series (Draft Board); `seriesPicks` is derived from them. */
  series: GameDraft[];
  /** The game being drafted now. */
  draft: GameDraft;
  bestOf: 3 | 5;
  /** Org shown on the Orgs screen; separate from the Match Prep opponent (D-103). */
  orgTeam: string;
  /** Opponent and patch the Draft analysis was run for; null until the first "Analyse" (D-104). */
  draftScope: { team: string; patch: string | null } | null;
}

interface SetupProps {
  meta: Meta;
  value: SetupState;
  onChange: (next: SetupState) => void;
}

function TeamSlots({ label, cls, teamId, picks, meta, locked, onTeam, onPick }: {
  label: string; cls: "ours" | "theirs"; teamId: string; picks: Pick[]; meta: Meta; locked: Set<string>;
  onTeam: (id: string) => void; onPick: (role: Pick["role"], champion: string) => void;
}) {
  return (
    <div className="team">
      <div className="team-h">
        <span className={`dot ${cls === "ours" ? "us" : "them"}`} />
        <span>{label}</span>
        <select aria-label={`${label} team`} value={teamId} onChange={(e) => onTeam(e.target.value)}>
          {meta.teams.map((t) => (
            <option key={String(t.team_id)} value={String(t.team_id)}>{String(t.name)}</option>
          ))}
        </select>
      </div>
      <div className="slots">
        {ROLES.map((role) => {
          const pick = picks.find((p) => p.role === role);
          // A drafted champion may be off-meta for this role (fewer than 3 pro games): keep it listed.
          const listed = meta.champions[role] ?? [];
          const options = pick?.champion && !listed.includes(pick.champion) ? [pick.champion, ...listed] : listed;
          return (
            <span className="slot" key={role}>
              <b>{ROLE_LABEL[role]}</b>
              {pick?.champion && <Portrait name={pick.champion} side={cls === "ours" ? "us" : "them"} />}
              <select aria-label={`${label} ${role}`} value={pick?.champion ?? ""} onChange={(e) => onPick(role, e.target.value)}>
                {options.map((c) => (
                  <option key={c} value={c} disabled={locked.has(c)}>{locked.has(c) ? `${c} (locked)` : c}</option>
                ))}
              </select>
            </span>
          );
        })}
      </div>
    </div>
  );
}

/** The Edit-lineup drawer: both teams and comps, side and game number; locked Fearless champions are disabled. */
export function Setup({ meta, value, onChange }: SetupProps) {
  const locked = new Set(value.seriesPicks.flat());
  const setPick = (who: "ours" | "theirs", role: Pick["role"], champion: string) =>
    onChange({ ...value, [who]: value[who].map((p) => (p.role === role ? { ...p, champion } : p)) });
  return (
    <div className="drawer" aria-label="Edit lineup">
      <TeamSlots label={`Our team (${value.side} side)`} cls="ours" teamId={value.ourTeam} picks={value.ours} meta={meta}
        locked={locked} onTeam={(id) => onChange({ ...value, ourTeam: id })} onPick={(r, c) => setPick("ours", r, c)} />
      <div className="team">
        <TeamSlots label={`Opponent (${value.side === "blue" ? "red" : "blue"} side)`} cls="theirs" teamId={value.theirTeam}
          picks={value.theirs} meta={meta} locked={locked} onTeam={(id) => onChange({ ...value, theirTeam: id })}
          onPick={(r, c) => setPick("theirs", r, c)} />
        <div className="slots">
          <span className="slot">
            <b>SIDE</b>
            <select aria-label="Our side" value={value.side} onChange={(e) => {
              const side = e.target.value as "blue" | "red";
              onChange({ ...value, side, draft: { ...value.draft, ourSide: side } }); // the game being drafted follows
            }}>
              <option value="blue">We are blue</option>
              <option value="red">We are red</option>
            </select>
          </span>
          <span className="slot">
            <b>SERIES</b>
            <select aria-label="Series length" value={value.bestOf} onChange={(e) => onChange({ ...value, bestOf: Number(e.target.value) as 3 | 5 })}>
              <option value={5}>Best of 5</option>
              <option value={3}>Best of 3</option>
            </select>
          </span>
          <span className="slot">
            <b>GAME</b>
            <select aria-label="Game in series" value={value.gameNumber}
              onChange={(e) => onChange({ ...value, gameNumber: Number(e.target.value) })}>
              {[1, 2, 3, 4, 5].map((n) => <option key={n} value={n}>{n} of series</option>)}
            </select>
          </span>
        </div>
      </div>
    </div>
  );
}
