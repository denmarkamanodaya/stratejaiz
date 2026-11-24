// Ask stratejaiz drawer (PQ Q4, Q5; D-158): a coach types or speaks a question and gets an answer built
// only from engine numbers. Opens from the rail or "/", closes with Esc. History lives in memory only
// (never localStorage). Voice is push-to-talk (mic button or M outside inputs) through services/voice.
import { type FormEvent, useCallback, useEffect, useRef, useState } from "react";
import { ApiError, type AskContext, type AskOut, api } from "../../services/api";
import { loadPrefs, savePrefs } from "../../services/prefs";
import { canListen, canSpeak, listen, speak, stopSpeaking } from "../../services/voice";
import { AskAnswer, answerText } from "./AskAnswer";

interface Turn { id: number; question: string; out?: AskOut; error?: string }

/** Starter questions shown before the first ask. */
const STARTERS = [
  "What is their record?",
  "How often do they take first dragon?",
  "Who counters Rumble top?",
  "What's our draft chance?",
  "What can I ask?",
];

const isTyping = (t: EventTarget | null) =>
  t instanceof HTMLElement && (t.isContentEditable || ["INPUT", "TEXTAREA", "SELECT"].includes(t.tagName));

export interface AskDrawerProps {
  /** Whether the drawer is shown. */
  open: boolean;
  /** Closes the drawer. */
  onClose: () => void;
  /** On-screen setup sent with every question (team ids, side, patch, picks, screen). */
  context: AskContext;
  /** Human labels for the context, shown as chips. */
  chips: string[];
}

function MicGlyph() {
  return (
    <svg className="i" viewBox="0 0 24 24" aria-hidden="true">
      <rect x="9" y="3" width="6" height="11" /><path d="M5 11a7 7 0 0 0 14 0M12 18v3M8 21h8" />
    </svg>
  );
}

/** The Ask drawer, docked beside the rail. */
export function AskDrawer({ open, onClose, context, chips }: AskDrawerProps) {
  const [text, setText] = useState("");
  const [turns, setTurns] = useState<Turn[]>([]);
  const [busy, setBusy] = useState(false);
  const [listening, setListening] = useState(false);
  const [voiceError, setVoiceError] = useState<string | null>(null);
  const [readAloud, setReadAloud] = useState(() => loadPrefs().readAloud);
  const inputRef = useRef<HTMLInputElement>(null);
  const logRef = useRef<HTMLDivElement>(null);
  const stopRef = useRef<(() => void) | null>(null);
  const ctrlRef = useRef<AbortController | null>(null);
  const nextId = useRef(1);
  const ctxRef = useRef(context);
  ctxRef.current = context;
  const readRef = useRef(readAloud);
  readRef.current = readAloud;
  const voice = canListen();

  const ask = useCallback((raw: string) => {
    const question = raw.trim().slice(0, 300);
    if (!question) return;
    ctrlRef.current?.abort();
    const ctrl = new AbortController();
    ctrlRef.current = ctrl;
    const id = nextId.current++;
    setTurns((t) => [...t, { id, question }]);
    setText("");
    setBusy(true);
    api.ask({ question, context: ctxRef.current }, ctrl.signal)
      .then((out) => {
        setTurns((t) => t.map((x) => (x.id === id ? { ...x, out } : x)));
        if (readRef.current) speak(answerText(out));
      })
      .catch((e: unknown) => {
        if (ctrl.signal.aborted) { setTurns((t) => t.filter((x) => x.id !== id)); return; }
        const msg = e instanceof ApiError ? e.message : String(e);
        setTurns((t) => t.map((x) => (x.id === id ? { ...x, error: msg } : x)));
      })
      .finally(() => { if (ctrlRef.current === ctrl) setBusy(false); });
  }, []);

  const startTalk = useCallback(() => {
    if (stopRef.current || !canListen()) return;
    setVoiceError(null);
    stopSpeaking();
    const stop = listen({
      onText: setText,
      onEnd: (heard) => { stopRef.current = null; setListening(false); if (heard) ask(heard); },
      onError: (code) => setVoiceError(code === "not-allowed" ? "Microphone blocked in this browser." : `Voice stopped (${code}).`),
    });
    if (stop) { stopRef.current = stop; setListening(true); }
  }, [ask]);

  const endTalk = useCallback(() => { stopRef.current?.(); }, []);

  // Focus the box on open; stop voice and reading on close; return focus where it came from.
  useEffect(() => {
    if (!open) return;
    const back = document.activeElement as HTMLElement | null;
    inputRef.current?.focus();
    return () => { stopRef.current?.(); stopSpeaking(); back?.focus?.(); };
  }, [open]);

  // Esc closes; M (outside inputs) is push-to-talk.
  useEffect(() => {
    if (!open) return;
    const down = (e: KeyboardEvent) => {
      if (e.key === "Escape") { e.preventDefault(); onClose(); return; }
      if ((e.key === "m" || e.key === "M") && !e.repeat && !e.metaKey && !e.ctrlKey && !e.altKey && !isTyping(e.target) && voice) {
        e.preventDefault(); startTalk();
      }
    };
    const up = (e: KeyboardEvent) => { if ((e.key === "m" || e.key === "M") && stopRef.current) endTalk(); };
    window.addEventListener("keydown", down);
    window.addEventListener("keyup", up);
    return () => { window.removeEventListener("keydown", down); window.removeEventListener("keyup", up); };
  }, [open, onClose, startTalk, endTalk, voice]);

  useEffect(() => { logRef.current?.scrollTo({ top: logRef.current.scrollHeight }); }, [turns]);
  useEffect(() => () => ctrlRef.current?.abort(), []);

  const cite = (href: string) => { onClose(); window.location.hash = href.replace(/^#/, ""); };
  const toggleRead = () => {
    const v = !readAloud;
    setReadAloud(v);
    savePrefs({ ...loadPrefs(), readAloud: v });
    if (!v) stopSpeaking();
  };
  const submit = (e: FormEvent) => { e.preventDefault(); if (!busy) ask(text); };

  return (
    <>
      <div className={`ask-scrim${open ? " on" : ""}`} onClick={onClose} aria-hidden="true" />
      <aside className={`ask-drawer${open ? " on" : ""}`} role="dialog" aria-modal="false" aria-label="Ask stratejaiz" aria-hidden={!open} inert={!open}>
        <header className="ask-head">
          <div>
            <span className="kicker">Engine answers · no AI model</span>
            <h2>Ask stratejaiz</h2>
          </div>
          <button type="button" className="iconbtn ask-x" onClick={onClose} aria-label="Close Ask (Esc)">Esc</button>
        </header>

        {chips.length > 0 && (
          <div className="ask-ctx" aria-label="Context sent with each question">
            <span className="kicker">Context</span>
            {chips.map((c) => <span key={c} className="ask-ctxchip">{c}</span>)}
          </div>
        )}

        <div className="ask-log" ref={logRef} aria-live="polite">
          {turns.length === 0 && (
            <div className="ask-empty">
              <p>Ask about records, objectives, counters, the draft or a team's habits. Every number comes from the engine with its sample size.</p>
              <div className="ask-sugs">
                {STARTERS.map((s) => <button key={s} type="button" className="ask-chip" onClick={() => ask(s)}>{s}</button>)}
              </div>
            </div>
          )}
          {turns.map((t) => (
            <div key={t.id} className="ask-turn">
              <p className="ask-q"><span className="kicker">You</span> {t.question}</p>
              {!t.out && !t.error && <p className="ask-loading" role="status">Reading the engine…</p>}
              {t.error && (
                <p className="ask-error" role="alert">
                  Could not reach the engine: {t.error}{" "}
                  <button type="button" className="ask-chip" onClick={() => ask(t.question)}>Try again</button>
                </p>
              )}
              {t.out && <AskAnswer out={t.out} onAsk={ask} onCite={cite} />}
            </div>
          ))}
        </div>

        <form className="ask-form" onSubmit={submit}>
          <input ref={inputRef} className="ask-input" type="text" value={text} maxLength={300}
            onChange={(e) => setText(e.target.value)} placeholder={listening ? "Listening…" : "Ask a question…"}
            aria-label="Question" autoComplete="off" />
          {voice && (
            <button type="button" className={`ask-mic${listening ? " on" : ""}`} aria-pressed={listening}
              aria-label="Hold to talk (or hold M)" title="Hold to talk (or hold M)"
              onPointerDown={(e) => { e.preventDefault(); startTalk(); }} onPointerUp={endTalk} onPointerLeave={endTalk} onPointerCancel={endTalk}
              onKeyDown={(e) => { if ((e.key === " " || e.key === "Enter") && !e.repeat) { e.preventDefault(); startTalk(); } }}
              onKeyUp={(e) => { if (e.key === " " || e.key === "Enter") endTalk(); }}>
              <MicGlyph />
            </button>
          )}
          <button type="submit" className="iconbtn primary ask-go" disabled={busy || !text.trim()}>Ask</button>
        </form>
        <div className="ask-foot">
          {voice && <span className="ask-privacy">Hold the mic or M to talk. Speech-to-text may use your browser vendor's service.</span>}
          {voiceError && <span className="ask-verr" role="alert">{voiceError}</span>}
          {canSpeak() && (
            <label className="ask-read-toggle">
              <input type="checkbox" checked={readAloud} onChange={toggleRead} /> Read answers aloud
            </label>
          )}
        </div>
      </aside>
    </>
  );
}
