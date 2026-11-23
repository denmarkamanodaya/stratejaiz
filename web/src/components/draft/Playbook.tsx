import { useEffect, useState } from "react";
import { clock, pct, ROLE_LABEL } from "../../lib/format";
import { OBJ_LABEL } from "../../lib/markers";
import { ApiError, api, type Playbook as Book } from "../../services/api";
import { ItemIcon, Portrait } from "../Icons";
import { N } from "../ui/N";
import { InfoTip } from "../ui/InfoTip";

type Play = Book["plays"][number];

/** One fixed sentence per play kind; every number comes from the engine (hard rule 3). */
function sentence(p: Play): string {
  switch (p.kind) {
    case "jungle_start": return `Their jungler starts on the ${p.side} side in ${pct(p.share)} of games (usual path: ${(p.path ?? "").replaceAll("_", " ")}).`;
    case "first_gank": return `First gank lands ${p.lane} most often (${pct(p.share)}), around ${clock(p.t ?? 0)}.`;
    case "objective": return `${OBJ_LABEL[p.objective ?? ""] ?? p.objective}: usually taken around ${clock(p.t ?? 0)}; they get the first one ${pct(p.share)} of the time.`;
    case "snowball": return `When ahead by 2,000 gold at 15:00, they win ${pct(p.share)}.`;
    case "comeback": return `When behind by 2,000 gold at 15:00, they come back ${pct(p.share)}.`;
    case "early_kills": return `They average ${p.value} kills before 10:00.`;
    default: return p.kind;
  }
}

/** Step 2: the opponent's playbook for the chosen patch window (D-104). */
export function Playbook({ team, patch, onLoaded }: { team: string; patch: string | null; onLoaded?: (book: Book | null) => void }) {
  const [book, setBook] = useState<Book | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const ctrl = new AbortController();
    setBook(null);
    onLoaded?.(null);
    api.playbook(team, patch, ctrl.signal)
      .then((b) => { setBook(b); setError(null); onLoaded?.(b); })
      .catch((e) => { if (!ctrl.signal.aborted) setError(e instanceof ApiError ? e.message : String(e)); });
    return () => ctrl.abort();
    // onLoaded is the parent's state setter (stable), so it is not a dependency.
  }, [team, patch]);

  if (error) return <div className="error">{error}</div>;
  if (!book) return <div className="panel skeleton">Reading their playbook…</div>;
  const f = book.form;
  return (
    <section className="panel">
      <div className="ph"><h2>{book.team} playbook</h2><span className="lbl">{patch ? `Patch ${patch}` : "All patches"} · W {f.wins} · L {f.losses}</span></div>
      <div className="grid3 pb-form">
        <div className="tile"><span className="v num">{pct(f.win_rate)}</span><span className="k">{book.team}'s record: won {f.wins} of {f.games}
          <InfoTip label={`About ${book.team}'s record`} text={`How often ${book.team} won across all their pro games${patch ? ` on patch ${patch}` : ""}, against every opponent. It describes them in general, not this match, and the draft does not change it.`} /></span><N n={f.games} /></div>
        <div className="tile"><span className="v num">{f.avg_gd15 == null ? "n/a" : `${f.avg_gd15 >= 0 ? "+" : "−"}${Math.abs(Math.round(f.avg_gd15))}`}</span><span className="k">Gold lead at 15 min</span><N n={f.gd15_n} /></div>
        <div className="tile"><span className="v num">{f.avg_duration_s ? clock(f.avg_duration_s) : "n/a"}</span><span className="k">Average game length</span><N n={f.games} /></div>
      </div>
      <div className="pb-cols">
        <div>
          <span className="lbl">They usually pick</span>
          {book.roles.map((r) => (
            <div className="pb-role" key={r.role}>
              <span className="rl">{ROLE_LABEL[r.role]}<small>{r.player ?? "—"}</small></span>
              <div className="pb-champs">
                {r.champions.map((c) => (
                  <div className="pb-champ" key={c.champion} title={c.build ? `Core: ${c.build.items.join(" > ")} (n ${c.build.n})` : "No core build data"}>
                    <Portrait name={c.champion} side="them" />
                    <div>
                      <b>{c.champion}</b>
                      <span className="meta num">{c.wins}/{c.picks}{c.edge != null && <> · {c.edge >= 0 ? "+" : "−"}{Math.abs(Math.round(c.edge * 100))} pts</>}
                        {c.usage_score != null && <> · <span className="usage" title="Usage score (Settings): win rate and games combined">score {c.usage_score.toFixed(0)}</span></>}</span>
                      <span className="pb-items">{c.build?.items.map((it) => <ItemIcon key={it} name={it} />)}</span>
                    </div>
                    <N n={c.picks} lowData={c.low_data} />
                  </div>
                ))}
                {r.champions.length === 0 && <span className="meta">No games in this window.</span>}
              </div>
            </div>
          ))}
        </div>
        <div>
          <span className="lbl">Possible game plays <small>(all patches)</small></span>
          <ul className="pb-plays">
            {book.plays.map((p, i) => <li key={i}>{sentence(p)} <N n={p.n} lowData={p.low_data} /></li>)}
          </ul>
          <div className="caveat">What pros on this team did and how often; options to plan around, not certainties.</div>
        </div>
      </div>
    </section>
  );
}
