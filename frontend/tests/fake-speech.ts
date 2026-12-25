/**
 * A pretend speech engine. The test says what the browser hears, and sees in `log` what happens in which order.
 * It also guards the most important rule in every test: nobody listens while Genie speaks.
 */
import type { Recognition, SpeechEngine } from "../src/lib/voice.ts";

type Part = { text: string; final?: boolean; confidence?: number };

export function fakeSpeech({ silent = false } = {}) {
  const log: string[] = [];
  const queue: SpeechSynthesisUtterance[] = []; // spoken now, or waiting for its turn
  let microphone: FakeRecognition | null = null; // the one that is open

  class FakeRecognition implements Recognition {
    lang = "";
    interimResults = false;
    onstart: Recognition["onstart"] = null;
    onresult: Recognition["onresult"] = null;
    onerror: Recognition["onerror"] = null;
    onend: Recognition["onend"] = null;

    start() {
      if (queue.length) throw new Error("Genie would hear itself");
      log.push("start");
      fake.last = this;
    }
    /** The user has allowed the microphone, and it is open. */
    open() {
      microphone = this;
      this.onstart?.();
    }
    hear(...parts: Part[]) {
      this.onresult?.({
        results: parts.map(({ text, final = false, confidence = 0 }) => Object.assign([{ transcript: text, confidence }], { isFinal: final })),
      });
    }
    end() {
      microphone = null;
      this.onend?.();
    }
    fail(error: string) {
      microphone = null;
      this.onerror?.({ error });
    }
    stop() {
      log.push("stop");
    }
    abort() {
      log.push("abort");
      this.fail("aborted"); // real browsers send these too, although we asked for it
      this.end();
    }
  }

  const engine: SpeechEngine = {
    Recognition: FakeRecognition,
    Utterance: class {
      text: string;
      constructor(text: string) {
        this.text = text;
      }
    } as unknown as SpeechEngine["Utterance"],
    synthesis: {
      speak(sentence: SpeechSynthesisUtterance) {
        if (microphone) throw new Error("Genie would hear itself");
        queue.push(sentence);
        if (sentence.text) log.push(`say: ${sentence.text}`);
      },
      cancel() {
        if (queue.some((sentence) => sentence.text)) log.push("quiet");
        const interrupted = queue.splice(0);
        interrupted.forEach((sentence) => sentence.onerror?.({} as SpeechSynthesisErrorEvent));
      },
      getVoices: () => fake.voices,
    },
  };
  if (silent) delete engine.synthesis;

  const fake = {
    engine, log,
    voices: [] as SpeechSynthesisVoice[],
    last: null as unknown as FakeRecognition, // made by the latest tap
    sentence: () => queue[0],
    /** Genie comes to the end of everything it had to say. */
    finishSpeaking() {
      while (queue.length) queue.shift()!.onend?.({} as SpeechSynthesisEvent);
    },
  };
  return fake;
}
