/**
 * Talking with Genie: listening after a tap on the microphone, and reading answers aloud. The speech engine that is built
 * into the browser does the work. Nothing in here knows React, the server or orders, so the tests can use a pretend engine.
 *
 * Two rules:
 * 1. The microphone opens only in listen(), and only a tap calls that.
 * 2. Never listen and speak at the same time, because Genie must not hear itself.
 */

const LANGUAGE = "en-IN";
const SECOND_CHOICE = "en-US"; // for a browser that can listen to English, but not to Indian English

const QUIET_MS = 300; // from Genie's last word to the open microphone: a loudspeaker stops a little late
// Browsers notice themselves when somebody stops talking. These are for the times when they don't.
const NO_WORDS_MS = 10_000;
const NO_NEW_WORDS_MS = 4_000;
const LAST_WORDS_MS = 2_000; // after we asked the browser to finish

const NOT_CAUGHT = "I didn't catch that. Tap the microphone and speak again, or just type.";
const NOT_HERE = "This browser doesn't let me listen. Please type instead.";
/** What the user reads, for each error that the browser can name. */
const PROBLEMS: Record<string, string> = {
  "not-allowed": "The microphone is blocked. Allow it for this page in your browser's settings, or just type.",
  "audio-capture": "I can't find a microphone. Connect one, or just type.",
  network: "Your browser can't reach its speech service. Check your internet, or just type.",
  "service-not-allowed": NOT_HERE,
  "language-not-supported": NOT_HERE,
};

export type VoiceState = {
  /** starting: the browser prepares, and may ask for the microphone. listening: the microphone is open. */
  phase: "off" | "starting" | "listening" | "speaking";
  words: string; // heard so far
  problem: string | null; // why listening did not work
  canListen: boolean; // false: show no microphone button
  canSpeak: boolean;
  muted: boolean;
};

/** Gets the words, and how sure the browser is about them: from 0 to 1, and 0 if it does not say. */
export type OnHeard = (words: string, confidence: number) => void;

/** The part of the browser's SpeechRecognition that we use. TypeScript does not know this class yet. */
export type Recognition = {
  lang: string;
  interimResults: boolean;
  onstart: (() => void) | null;
  onresult: ((event: { results: ArrayLike<ArrayLike<{ transcript: string; confidence: number }> & { isFinal: boolean }> }) => void) | null;
  onerror: ((event: { error: string }) => void) | null;
  onend: (() => void) | null;
  start(): void;
  stop(): void; // finish: the last words still come
  abort(): void; // forget it
};

export type SpeechEngine = {
  Recognition?: new () => Recognition;
  synthesis?: Pick<SpeechSynthesis, "speak" | "cancel" | "getVoices">;
  Utterance: new (text: string) => SpeechSynthesisUtterance;
};

export function browserEngine(): SpeechEngine {
  const page = window as unknown as Record<string, unknown>;
  return {
    Recognition: (page.SpeechRecognition ?? page.webkitSpeechRecognition) as SpeechEngine["Recognition"],
    synthesis: page.speechSynthesis as SpeechEngine["synthesis"],
    Utterance: page.SpeechSynthesisUtterance as SpeechEngine["Utterance"],
  };
}

export class Voice {
  state: VoiceState;
  /** Is told every new state. null: the chat is not on the screen any more, so a late answer is not read aloud. */
  onChange: ((state: VoiceState) => void) | null = null;

  private engine: SpeechEngine;
  private language = LANGUAGE; // to listen
  private recognition: Recognition | null = null; // the one we listen with. Events of an older one are ignored.
  private reading: SpeechSynthesisUtterance[] = []; // kept here, because Chrome can forget a sentence that nobody holds
  private timer: ReturnType<typeof setTimeout> | undefined;

  constructor(engine: SpeechEngine, muted: boolean) {
    this.engine = engine;
    const canListen = Boolean(engine.Recognition);
    this.state = { phase: "off", words: "", problem: null, canListen, canSpeak: Boolean(engine.synthesis), muted };
    engine.synthesis?.cancel(); // after a reload, Chrome goes on with the old sentence
    engine.synthesis?.getVoices(); // Chrome loads its voices only after somebody has asked for them
  }

  // ---------- Listening ----------

  /** The microphone button. */
  listen(onHeard: OnHeard) {
    const { synthesis, Utterance } = this.engine;
    const wasSpeaking = this.state.phase === "speaking";
    this.stop();
    // An iPhone lets a page speak only if it did so once during a tap. This sentence is empty, so nobody hears it.
    synthesis?.speak(new Utterance(""));
    synthesis?.cancel();
    this.change({ phase: "starting" });
    this.timer = setTimeout(() => this.openMicrophone(onHeard), wasSpeaking ? QUIET_MS : 0);
  }

  private openMicrophone(onHeard: OnHeard) {
    let confidence = 0;
    let recognition: Recognition | null = null;

    /** Comes once: with the words, or with the reason why there are none. Some browsers send an error without an end. */
    const done = (error: string | null) => {
      if (this.recognition !== recognition) return; // stopped by us, or done already
      const { words } = this.state;
      clearTimeout(this.timer);
      this.recognition = null;
      if (error === "language-not-supported" && this.language === LANGUAGE) {
        this.language = SECOND_CHOICE;
        this.change({ phase: "starting", words: "" });
        return this.openMicrophone(onHeard);
      }
      this.change({ phase: "off", words: "" });
      if (words && !error) return onHeard(words, confidence);
      const problem = PROBLEMS[error ?? ""] ?? NOT_CAUGHT;
      this.change({ problem, canListen: problem !== NOT_HERE });
    };

    try {
      recognition = this.recognition = new this.engine.Recognition!();
      recognition.lang = this.language;
      recognition.interimResults = true; // so that the words appear while the user is speaking
      // `continuous` stays off: one tap, one message. With it, iPhones with iOS 27 hear nothing the second time.
      recognition.onstart = () => {
        if (this.recognition !== recognition) return;
        this.change({ phase: "listening" });
        this.finishAfter(NO_WORDS_MS);
      };
      recognition.onresult = ({ results }) => {
        if (this.recognition !== recognition) return;
        const parts = Array.from(results);
        this.change({ phase: "listening", words: parts.map((part) => part[0].transcript.trim()).join(" ").trim() });
        // As sure as the least sure part. Words that may still change are not sure at all.
        confidence = Math.min(...parts.map((part) => (part.isFinal ? between0and1(part[0].confidence) : 0)));
        this.finishAfter(NO_NEW_WORDS_MS);
      };
      recognition.onerror = ({ error }) => done(error);
      recognition.onend = () => done(null);
      recognition.start();
    } catch {
      done("service-not-allowed"); // for example Firefox, if the user has switched its AI features off
    }
  }

  private finishAfter(ms: number) {
    clearTimeout(this.timer);
    this.timer = setTimeout(() => this.finish(), ms);
  }

  /** "That was all": asks the browser for the last words. They come with its usual events. */
  finish() {
    const { recognition } = this;
    if (this.state.phase !== "listening" || !recognition) return;
    recognition.stop();
    clearTimeout(this.timer);
    this.timer = setTimeout(() => {
      recognition.onend?.(); // no answer from the browser, so we take what we have
      recognition.abort();
    }, LAST_WORDS_MS);
  }

  // ---------- Speaking ----------

  /** Reads an answer aloud, unless Genie is muted or the microphone is open. */
  read(text: string) {
    const { synthesis, Utterance } = this.engine;
    if (!synthesis || !this.onChange || this.state.muted || this.state.phase !== "off") return;
    const voice = bestVoice(synthesis.getVoices());
    const reading = sentences(text).map((sentence) => {
      const utterance = new Utterance(sentence);
      utterance.lang = voice?.lang ?? LANGUAGE;
      utterance.voice = voice;
      return utterance;
    });
    const last = reading.at(-1);
    if (!last) return;
    last.onend = last.onerror = () => {
      if (this.reading === reading) this.change({ phase: "off" });
    };
    this.reading = reading;
    this.change({ phase: "speaking" });
    for (const utterance of reading) synthesis.speak(utterance);
  }

  mute(muted: boolean) {
    if (this.state.phase === "speaking") this.stop();
    this.change({ muted });
  }

  // ---------- Both ----------

  /** The user does something else: no more listening or speaking, and nothing is sent. */
  stop() {
    const { recognition } = this;
    const { phase, problem } = this.state;
    clearTimeout(this.timer);
    this.recognition = null; // first, so that the events of abort() change nothing
    recognition?.abort();
    this.reading = [];
    if (phase === "speaking") this.engine.synthesis?.cancel();
    if (phase !== "off" || problem) this.change({ phase: "off", words: "", problem: null });
  }

  private change(part: Partial<VoiceState>) {
    this.state = { ...this.state, ...part };
    this.onChange?.(this.state);
  }
}

/** Android can say -1 for "I don't know", and some browsers say nothing. Both become 0. */
const between0and1 = (confidence: number) => Math.min(Math.max(confidence || 0, 0), 1);

/** An Indian English voice if there is one, or else any English one. Voices on the device come first: they need no internet. */
export function bestVoice(voices: SpeechSynthesisVoice[]): SpeechSynthesisVoice | null {
  const points = ({ lang, localService }: SpeechSynthesisVoice) => (/^en[-_]IN$/i.test(lang) ? 2 : 0) + (localService ? 1 : 0);
  return voices.filter(({ lang }) => /^en([-_]|$)/i.test(lang)).sort((a, b) => points(b) - points(a))[0] ?? null;
}

/**
 * An answer as it should sound, sentence by sentence, because Chrome breaks off in the middle of a long text.
 * "Say yes and it's on its way" stays on the screen only. Should a microphone ever catch the end of what Genie says,
 * it will not be the word that orders.
 */
export function sentences(text: string): string[] {
  return text
    .replaceAll("**", "")
    .replace(/₹\s?(\d[\d,]*\d|\d)/g, (_, amount: string) => `${amount.replaceAll(",", "")} rupees`)
    .replace(/(\d) x /g, "$1 ") // "2 x Idli Sambar"
    .replace(/(\d) min\b/g, "$1 minutes")
    .replace(/([.!?])\s+/g, "$1\n")
    .split("\n")
    .map((sentence) => sentence.trim())
    .filter((sentence) => sentence && !/^say yes\b/i.test(sentence));
}
