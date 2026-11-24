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
export function Playbook({ team, patch, onLoaded, forDraft = false }: { team: string; patch: string | null; onLoaded?: (book: Book | null) => void;
  /** Match V2 draft (D-139): no record tiles, grouped plays and fast/slow-start tabs. */
  forDraft?: boolean }) {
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
      <div className="ph"><h2>{book.team} playbook</h2><span className="lbl">{patch ? `Patch ${patch}` : "All patches"}{forDraft ? "" : ` · W ${f.wins} · L ${f.losses}`}</span></div>
      {!forDraft && <div className="grid3 pb-form">
        <div className="tile"><span className="v num">{pct(f.win_rate)}</span><span className="k">{book.team}'s record: won {f.wins} of {f.games}
          <InfoTip label={`About ${book.team}'s record`} text={`How often ${book.team} won across all their pro games${patch ? ` on patch ${patch}` : ""}, against every opponent. It describes them in general, not this match, and the draft does not change it.`} /></span><N n={f.games} /></div>
        <div className="tile"><span className="v num">{f.avg_gd15 == null ? "n/a" : `${f.avg_gd15 >= 0 ? "+" : "−"}${Math.abs(Math.round(f.avg_gd15))}`}</span><span className="k">Gold lead at 15 min</span><N n={f.gd15_n} /></div>
        <div className="tile"><span className="v num">{f.avg_duration_s ? clock(f.avg_duration_s) : "n/a"}</span><span className="k">Average game length</span><N n={f.games} /></div>
      </div>}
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
        {forDraft ? <GamePlays book={book} /> : (
        <div>
          <span className="lbl">Possible game plays <small>(all patches)</small></span>
          <ul className="pb-plays">
            {book.plays.map((p, i) => <li key={i}>{sentence(p)} <N n={p.n} lowData={p.low_data} /></li>)}
          </ul>
          <div className="caveat">What pros on this team did and how often; options to plan around, not certainties.</div>
        </div>)}
      </div>
    </section>
  );
}

type Style = NonNullable<Book["styles"]>[number];
type FirstKey = "first_grub" | "first_dragon" | "first_herald" | "first_tower";
const STYLE_NAME = { fast: "Fast start", slow: "Slow start" } as const;
const FIRSTS: [FirstKey, string][] = [["first_grub", "First void grub"], ["first_dragon", "First dragon"], ["first_herald", "First Herald"], ["first_tower", "First tower"]];

/** A share as a bar against a reference (the other style, or 50%), with both numbers. */
function ShareBar({ label, v, ref, refLabel }: { label: string; v: number | null; ref: number | null; refLabel: string }) {
  return (
    <div className="pb2-bar">
      <span>{label}</span>
      <span className="pb2-track"><i style={{ width: `${(v ?? 0) * 100}%` }} />{ref != null && <b style={{ left: `${ref * 100}%` }} title={`${refLabel} ${pct(ref)}`} />}</span>
      <span className="num">{v == null ? "n/a" : pct(v)}{ref != null && <small> · {refLabel} {pct(ref)}</small>}</span>
    </div>
  );
}

/** Match V2 game plays (D-139): grouped facts for All games, then fast-start and slow-start tabs. */
function GamePlays({ book }: { book: Book }) {
  const [tab, setTab] = useState<"all" | "fast" | "slow">("all");
  const list: Style[] = book.styles ?? [];
  const styles = new Map(list.map((s) => [s.style, s]));
  const total = list.reduce((a, s) => a + s.games, 0);
  const cut = book.kills10_cut ?? 1;
  const tip = `Fast start = games where they had ${Math.floor(cut) + 1}+ kills by 10:00 (above the league median of ${cut}); slow start = the rest. It describes how their games began, not what they intended. All patches.`;
  const jungle = book.plays.filter((p) => p.kind === "jungle_start" || p.kind === "first_gank");
  const objectives = book.plays.filter((p) => p.kind === "objective").sort((a, b) => (a.t ?? 0) - (b.t ?? 0));
  const leads = book.plays.filter((p) => p.kind === "snowball" || p.kind === "comeback" || p.kind === "early_kills");
  return (
    <div className="pb2">
      <div className="pb2-head">
        <span className="lbl">Possible game plays <small>(all patches)</small></span>
        <div className="mo-tabs" role="tablist" aria-label="Game plays by start">
          {(["all", "fast", "slow"] as const).map((k) => (
            <button key={k} type="button" role="tab" aria-selected={tab === k} disabled={k !== "all" && !styles.get(k)} onClick={() => setTab(k)}>
              {k === "all" ? "All games" : STYLE_NAME[k]}{k !== "all" && styles.get(k) ? ` · ${styles.get(k)!.games}` : ""}
            </button>
          ))}
          <InfoTip label="About fast and slow starts" text={tip} />
        </div>
      </div>
      {tab === "all" ? (
        <>
          <div className="pb2-group"><span className="kicker">Early jungle</span>
            {jungle.map((p, i) => <div key={i} className="pb2-row">{sentence(p)} <N n={p.n} lowData={p.low_data} /></div>)}</div>
          <div className="pb2-group"><span className="kicker">Objectives · usual time, and how often they take the first one</span>
            {objectives.map((p, i) => (
              <div key={i} className="pb2-obj"><span className="num">{clock(p.t ?? 0)}</span>
                <ShareBar label={OBJ_LABEL[p.objective ?? ""] ?? p.objective ?? ""} v={p.share ?? null} ref={0.5} refLabel="even" />
                <N n={p.n} lowData={p.low_data} /></div>
            ))}</div>
          <div className="pb2-group"><span className="kicker">Leads</span>
            {leads.map((p, i) => <div key={i} className="pb2-row">{sentence(p)} <N n={p.n} lowData={p.low_data} /></div>)}</div>
        </>
      ) : (() => {
        const s = styles.get(tab)!;
        const o = styles.get(tab === "fast" ? "slow" : "fast") ?? null;
        const other = tab === "fast" ? "slow" : "fast";
        const diffs = FIRSTS.map(([k, l]) => ({ l, d: (s[k] ?? 0) - (o?.[k] ?? 0), v: s[k], w: o?.[k] ?? null }))
          .sort((a, b) => Math.abs(b.d) - Math.abs(a.d));
        const top = o && diffs[0] && Math.abs(diffs[0].d) >= 0.1 ? diffs[0] : null;
        return (
          <div className="pb2-style">
            <p className="pb2-lead">{STYLE_NAME[tab]}: {s.games} of their {total} games ({pct(total ? s.games / total : null)}) <N n={s.n} lowData={s.low_data} />
              {top && <> · In {STYLE_NAME[tab].toLowerCase()}s they take {top.l.toLowerCase()} {pct(top.v)} vs {pct(top.w)}.</>}</p>
            <div className="pb2-kpis">
              <span><b className="num">{pct(s.win_rate)}</b><small>won{o ? ` · ${other} ${pct(o.win_rate)}` : ""}</small></span>
              <span><b className="num">{s.gd15 == null ? "n/a" : `${s.gd15 >= 0 ? "+" : "−"}${Math.abs(Math.round(s.gd15))}`}</b><small>gold at 15:00{o?.gd15 != null ? ` · ${other} ${o.gd15 >= 0 ? "+" : "−"}${Math.abs(Math.round(o.gd15))}` : ""}</small></span>
              <span><b className="num">{s.avg_duration_s ? clock(s.avg_duration_s) : "n/a"}</b><small>game length{o?.avg_duration_s ? ` · ${other} ${clock(o.avg_duration_s)}` : ""}</small></span>
            </div>
            {FIRSTS.map(([k, l]) => <ShareBar key={k} label={l} v={s[k]} ref={o?.[k] ?? null} refLabel={other} />)}
          </div>
        );
      })()}
      <div className="caveat">What pros on this team did and how often; options to plan around, not certainties.</div>
    </div>
  );
}
