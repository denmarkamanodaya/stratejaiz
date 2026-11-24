// Voice for Ask (PQ Q5): the only module that touches the Web Speech APIs (SpeechRecognition /
// webkitSpeechRecognition and speechSynthesis). Feature-detected; never asks for the microphone
// itself (the browser prompts when recognition starts). Speech-to-text may run on the browser
// vendor's service; nothing else leaves the page.

/** The small slice of the Web Speech recognition API we use (lib.dom has no types for it). */
interface RecognitionResult { readonly isFinal: boolean; readonly 0: { readonly transcript: string } }
interface RecognitionEvent { readonly resultIndex: number; readonly results: ArrayLike<RecognitionResult> }
interface Recognition {
  lang: string; continuous: boolean; interimResults: boolean;
  onresult: ((e: RecognitionEvent) => void) | null;
  onerror: ((e: { readonly error: string }) => void) | null;
  onend: (() => void) | null;
  start(): void; stop(): void; abort(): void;
}
type RecognitionCtor = new () => Recognition;

const recognitionCtor = (): RecognitionCtor | null => {
  if (typeof window === "undefined") return null;
  const w = window as unknown as { SpeechRecognition?: RecognitionCtor; webkitSpeechRecognition?: RecognitionCtor };
  return w.SpeechRecognition ?? w.webkitSpeechRecognition ?? null;
};

/** True when this browser can turn speech into text. */
export const canListen = (): boolean => recognitionCtor() !== null;

/** True when this browser can read text aloud. */
export const canSpeak = (): boolean => typeof window !== "undefined" && "speechSynthesis" in window;

export interface ListenHandlers {
  /** Called with the transcript so far (final + interim) on every result. */
  onText: (text: string) => void;
  /** Called once when listening ends, with the final transcript ("" when nothing was heard). */
  onEnd: (text: string) => void;
  /** Called with the browser's error code (e.g. "not-allowed", "no-speech"). */
  onError: (code: string) => void;
}

/** Starts push-to-talk listening; returns a stop function (release). Null when unsupported. */
export function listen(h: ListenHandlers): (() => void) | null {
  const Ctor = recognitionCtor();
  if (!Ctor) return null;
  const rec = new Ctor();
  rec.lang = navigator.language || "en-US";
  rec.continuous = true;
  rec.interimResults = true;
  let finalText = "";
  let interim = "";
  rec.onresult = (e) => {
    interim = "";
    for (let i = e.resultIndex; i < e.results.length; i++) {
      const r = e.results[i]!;
      if (r.isFinal) finalText += r[0].transcript; else interim += r[0].transcript;
    }
    h.onText((finalText + interim).trim());
  };
  rec.onerror = (e) => { if (e.error !== "aborted") h.onError(e.error); };
  rec.onend = () => h.onEnd((finalText + interim).trim());
  try { rec.start(); } catch (e) { h.onError(e instanceof Error ? e.message : "start-failed"); return null; }
  return () => { try { rec.stop(); } catch { /* already stopped */ } };
}

/** Reads `text` aloud, replacing anything still being read. No-op when unsupported. */
export function speak(text: string): void {
  if (!canSpeak() || !text.trim()) return;
  window.speechSynthesis.cancel();
  const u = new SpeechSynthesisUtterance(text);
  u.lang = navigator.language || "en-US";
  window.speechSynthesis.speak(u);
}

/** Stops any reading in progress. */
export function stopSpeaking(): void {
  if (canSpeak()) window.speechSynthesis.cancel();
}
