/** Listening and speaking, with a pretend speech engine and a pretend clock. Run it with: npm test */
import assert from "node:assert/strict";
import { beforeEach, mock, test } from "node:test";
import { bestVoice, sentences, Voice } from "../src/lib/voice.ts";
import { fakeSpeech } from "./fake-speech.ts";

const wait = (ms: number) => mock.timers.tick(ms);

let fake: ReturnType<typeof fakeSpeech>;
let voice: Voice;
let heard: [string, number][]; // what would be sent to the server

function setUp(options = {}, muted = false) {
  fake = fakeSpeech(options);
  voice = new Voice(fake.engine, muted);
  voice.onChange = () => {};
  heard = [];
}

/** The user taps the microphone and allows it. */
function tap() {
  voice.listen((words, confidence) => heard.push([words, confidence]));
  wait(300);
  fake.last.open();
}

beforeEach(() => {
  mock.timers.reset();
  mock.timers.enable({ apis: ["setTimeout"] });
  setUp();
});

// ---------- Listening ----------

test("a browser that cannot listen gets no microphone button", () => {
  delete fake.engine.Recognition;
  assert.equal(new Voice(fake.engine, false).state.canListen, false);
});

test("nobody asks for the microphone before a tap", () => {
  voice.read("Hello!");
  fake.finishSpeaking();
  wait(60_000);
  assert.deepEqual(fake.log, ["say: Hello!"]);
});

test("a tap opens the microphone, and the words appear as they are heard", () => {
  voice.listen((words, confidence) => heard.push([words, confidence]));
  wait(0);
  assert.equal(fake.last.lang, "en-IN");
  assert.equal(voice.state.phase, "starting"); // the browser may be asking the user, so do not claim to listen yet
  fake.last.open();
  assert.equal(voice.state.phase, "listening");

  fake.last.hear({ text: "butter" });
  assert.equal(voice.state.words, "butter");
  fake.last.hear({ text: "butter chicken for two", final: true, confidence: 0.9 });
  assert.deepEqual(heard, [], "nothing is sent while the user may still be speaking");
  fake.last.end();
  assert.deepEqual(heard, [["butter chicken for two", 0.9]]);
  assert.deepEqual([voice.state.phase, voice.state.words], ["off", ""]);
});

test("a browser that sends words without saying that it has started is listening too", () => {
  voice.listen(() => {});
  wait(0);
  fake.last.hear({ text: "idli" });
  assert.deepEqual([voice.state.phase, voice.state.words], ["listening", "idli"]);
});

test("the server hears how sure the browser is, and the least sure part counts", () => {
  for (const [parts, expected] of [
    [[{ text: "yes", final: true, confidence: 0.4 }], 0.4],
    [[{ text: "yes", final: false, confidence: 0.9 }], 0], // could still change
    [[{ text: "yes", final: true }], 0], // the browser does not say
    [[{ text: "yes", final: true, confidence: NaN }], 0],
    [[{ text: "yes", final: true, confidence: -1 }], 0], // Android's "I don't know"
    [[{ text: "two", final: true, confidence: 0.9 }, { text: " idli", final: true, confidence: 0.5 }], 0.5],
  ] as const) {
    setUp();
    tap();
    fake.last.hear(...parts);
    fake.last.end();
    assert.equal(heard[0][1], expected);
  }
  assert.equal(heard[0][0], "two idli");
});

test("a browser that does not notice the end is asked to finish", () => {
  tap();
  fake.last.hear({ text: "masala dosa" });
  wait(3_900);
  fake.last.hear({ text: "masala dosa please" }); // a new word: the user is not done
  wait(3_900);
  assert.ok(!fake.log.includes("stop"));
  wait(100);
  assert.ok(fake.log.includes("stop"));
  fake.last.hear({ text: "masala dosa please", final: true, confidence: 0.8 });
  fake.last.end();
  assert.deepEqual(heard, [["masala dosa please", 0.8]]);
});

test("a browser that never answers does not keep the microphone", () => {
  tap();
  fake.last.hear({ text: "yes" });
  voice.finish(); // the button: "send what I said"
  wait(2_000);
  assert.equal(fake.log.at(-1), "abort");
  assert.deepEqual(heard, [["yes", 0]], "these words were never final, so a yes does not count");
  assert.equal(voice.state.problem, null);
});

test("the cross sends nothing, also if the browser still has something to say", () => {
  tap();
  const { last } = fake;
  last.hear({ text: "butter chicken" });
  voice.stop();
  last.hear({ text: "butter chicken", final: true, confidence: 1 });
  last.end();
  wait(60_000);
  assert.deepEqual([heard, voice.state.phase, voice.state.words, voice.state.problem], [[], "off", "", null]);
});

// ---------- What can go wrong ----------

test("each problem has its own words, and nothing is sent", () => {
  for (const [error, words, canListen] of [
    ["not-allowed", /blocked.*or just type/, true],
    ["audio-capture", /can't find a microphone/, true],
    ["network", /can't reach its speech service/, true],
    ["no-speech", /didn't catch that/, true],
    ["aborted", /didn't catch that/, true], // what Safari says when it heard nothing
    ["service-not-allowed", /doesn't let me listen/, false], // and the button goes away
  ] as const) {
    setUp();
    tap();
    fake.last.fail(error);
    assert.match(voice.state.problem!, words);
    assert.equal(voice.state.canListen, canListen, error);
    fake.last.end(); // comes after the error in most browsers, and must not hide the reason
    assert.match(voice.state.problem!, words);
    assert.deepEqual([heard, voice.state.phase], [[], "off"]);
  }
});

test("without Indian English it listens to ordinary English, and without English the button goes away", () => {
  tap();
  const first = fake.last;
  first.fail("language-not-supported");
  assert.deepEqual([fake.last.lang, voice.state.phase, voice.state.problem], ["en-US", "starting", null]);
  first.end(); // too late, and about the first try
  assert.equal(voice.state.phase, "starting");
  fake.last.fail("language-not-supported");
  assert.deepEqual([voice.state.phase, voice.state.canListen], ["off", false]);
});

test("a connection that breaks in the middle sends no half sentence", () => {
  tap();
  fake.last.hear({ text: "butter chicken for" });
  fake.last.fail("network");
  assert.deepEqual(heard, []);
  assert.match(voice.state.problem!, /speech service/);
});

test("silence ends with a message, also if the browser says nothing at all", () => {
  tap();
  wait(10_000);
  wait(2_000);
  assert.equal(fake.log.at(-1), "abort");
  assert.match(voice.state.problem!, /didn't catch that/);
  tap();
  assert.equal(voice.state.problem, null, "the next tap starts fresh");
});

test("waiting for the user to allow the microphone takes as long as it takes", () => {
  voice.listen(() => {});
  wait(120_000);
  assert.equal(voice.state.phase, "starting");
});

test("a browser that refuses to start does not break the page", () => {
  fake.engine.Recognition = class {
    constructor() {
      throw new Error("switched off by the user");
    }
  } as never;
  voice.listen(() => {});
  wait(0);
  assert.deepEqual([voice.state.phase, voice.state.canListen], ["off", false]);
});

// ---------- Speaking ----------

const PREVIEW = "My pick: Kadai Paneer, spicy and rated 4.5.\n2 x Kadai Paneer (₹272, 16 min) from Dosa Co 25: ₹1,544, in about 34 minutes. " +
  "Shall I place this order? Say yes and it's on its way.";

test("the dishes, the total and the time are read aloud before the question", () => {
  voice.read(PREVIEW);
  assert.equal(voice.state.phase, "speaking");
  assert.deepEqual(fake.log, [
    "say: My pick: Kadai Paneer, spicy and rated 4.5.",
    "say: 2 Kadai Paneer (272 rupees, 16 minutes) from Dosa Co 25: 1544 rupees, in about 34 minutes.",
    "say: Shall I place this order?",
  ]);
  fake.finishSpeaking();
  assert.equal(voice.state.phase, "off");
});

test("Genie does not read out the word that orders", () => {
  const questions = [PREVIEW, "Are you sure? Say yes once more.", "Nothing is **ordered** yet. Say yes, or tap the button."];
  for (const sentence of questions.flatMap(sentences)) assert.doesNotMatch(sentence, /\byes\b/i);
});

test("a tap stops Genie first, and the microphone opens after a short silence", () => {
  voice.read("Your order is on its way. It should reach you in about 34 minutes.");
  voice.listen(() => {});
  assert.equal(fake.log.at(-1), "quiet");
  wait(299);
  assert.ok(!fake.log.includes("start"));
  wait(1);
  assert.equal(fake.log.at(-1), "start");
});

test("nothing is read while the microphone is open", () => {
  tap();
  voice.read("Hello!"); // the pretend engine would also throw an error here
  assert.ok(!fake.log.includes("say: Hello!"));
});

test("typing or a tap elsewhere ends the reading, and an old sentence changes nothing later", () => {
  voice.read("One. Two.");
  const old = fake.sentence();
  voice.stop();
  assert.deepEqual([fake.log.at(-1), voice.state.phase], ["quiet", "off"]);
  voice.read("Three.");
  old.onend?.({} as SpeechSynthesisEvent);
  assert.equal(voice.state.phase, "speaking");
});

test("mute ends the reading at once, and stays", () => {
  voice.read("One. Two.");
  voice.mute(true);
  assert.deepEqual([fake.log.at(-1), voice.state.phase, voice.state.muted], ["quiet", "off", true]);
  voice.read("Three.");
  voice.mute(false);
  voice.read("Four.");
  assert.equal(fake.log.at(-1), "say: Four.");
  assert.ok(!fake.log.includes("say: Three."));
});

test("mute does not close the microphone", () => {
  tap();
  voice.mute(true);
  assert.equal(voice.state.phase, "listening");
});

test("a late answer is not read to somebody who has left the chat", () => {
  voice.onChange = null;
  voice.read("Your order is on its way.");
  assert.deepEqual(fake.log, []);
});

test("a browser that can only listen still listens", () => {
  setUp({ silent: true });
  tap();
  fake.last.hear({ text: "idli", final: true, confidence: 1 });
  fake.last.end();
  voice.read("Hello!");
  assert.deepEqual([heard, voice.state.canSpeak, voice.state.phase], [[["idli", 1]], false, "off"]);
});

test("the voice is Indian English if possible, and rather one on the device", () => {
  const make = (name: string, lang: string, localService: boolean) => ({ name, lang, localService }) as SpeechSynthesisVoice;
  const [hindi, us, online, phone] = [make("a", "hi-IN", true), make("b", "en-US", true), make("c", "en-IN", false), make("d", "en_IN", true)];
  assert.equal(bestVoice([hindi, us, online, phone]), phone); // Android writes en_IN
  assert.equal(bestVoice([hindi, us, online]), online);
  assert.equal(bestVoice([hindi, us]), us);
  assert.equal(bestVoice([hindi]), null); // the browser chooses
});

// ---------- Outside of this file ----------

test("no header of ours blocks the microphone", async () => {
  const { default: next } = await import("../next.config.ts");
  const { default: vercel } = await import("../vercel.json", { with: { type: "json" } });
  const rules = [...((await next.headers?.()) ?? []), ...((vercel as { headers?: { headers: { key: string; value: string }[] }[] }).headers ?? [])];
  for (const { key, value } of rules.flatMap((rule) => rule.headers)) {
    if (/^permissions-policy$/i.test(key)) assert.match(value, /microphone=(\*|\(self)/);
  }
});
