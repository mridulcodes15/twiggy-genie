"use client";
/** The box at the bottom of the chat, to type or to speak. */
import { useState } from "react";
import type { Genie } from "@/lib/useGenie";
import { Icon } from "./Icons";
import styles from "./Composer.module.css";

export function Composer({ genie }: { genie: Genie }) {
  const [text, setText] = useState("");
  const { busy, voice } = genie;
  const speaking = voice.phase === "speaking";
  const starting = voice.phase === "starting";
  const listening = starting || voice.phase === "listening";

  function submit(event: React.FormEvent) {
    event.preventDefault(); // Enter in the box ends up here too
    if (busy || !text.trim()) return;
    genie.send(text);
    setText("");
  }

  function type(event: React.ChangeEvent<HTMLInputElement>) {
    setText(event.target.value);
    voice.stop(); // Genie is quiet when the user types
  }

  /** The cross sends nothing. What was heard goes into the box, where it can be corrected. */
  function stopListening() {
    setText(voice.words);
    voice.stop();
  }

  return (
    <div className={styles.area}>
      <div className={styles.top}>
        {genie.items.length > 0 && ( // the empty chat shows them already
          <button className={styles.browse} onClick={genie.showPlaces} disabled={busy}>
            <Icon name="pan" size={20} /> Restaurants
          </button>
        )}
        {genie.orders.length > 0 && (
          <button className={styles.browse} onClick={() => genie.show("orders")}>
            <Icon name="note" size={20} /> Your orders
          </button>
        )}
        {voice.canListen && voice.canSpeak && (
          <button
            className={speaking ? styles.muteSpeaking : styles.mute} onClick={voice.toggleMute}
            aria-label="Mute Genie's voice" aria-pressed={voice.muted}
          >
            <Icon name={voice.muted ? "muted" : "sound"} size={20} /> {speaking && "Mute"}
          </button>
        )}
      </div>

      {voice.problem && <p className={styles.problem} role="alert">{voice.problem}</p>}

      <form className={listening ? styles.openBox : styles.box} onSubmit={submit}>
        {listening ? (
          <>
            <button type="button" className={styles.cancel} onClick={stopListening} aria-label="Stop listening, send nothing">
              <Icon name="close" size={20} />
            </button>
            <p className={styles.heard}>
              <strong>{starting ? "Opening the microphone…" : "Listening…"}</strong>
              {voice.words}
            </p>
          </>
        ) : (
          <>
            <label className="sr-only" htmlFor="message">
              What would you like to eat?
            </label>
            <input
              id="message"
              value={text}
              onChange={type}
              autoFocus={text !== ""} // after the cross, to correct what was heard
              placeholder="What would you like to eat?"
              autoComplete="off"
              maxLength={1000}
              enterKeyHint="send"
            />
          </>
        )}
        {/* The microphone rests with aria-disabled: a really disabled button would lose the focus of the keyboard. */}
        {voice.phase === "listening" ? (
          <button
            type="button" className={styles.micOpen}
            onClick={voice.words ? voice.finish : voice.stop} aria-label={voice.words ? "Send what I said" : "Stop listening"}
          >
            <Icon name={voice.words ? "send" : "mic"} size={24} />
          </button>
        ) : starting || (voice.canListen && !text) ? (
          <button
            type="button" className={styles.mic} aria-label="Speak to Genie"
            onClick={starting ? undefined : genie.talk} aria-disabled={busy || starting}
          >
            <Icon name="mic" size={24} />
          </button>
        ) : (
          <button className={styles.send} disabled={busy || !text.trim()} aria-label="Send">
            <Icon name="send" size={24} />
          </button>
        )}
      </form>
    </div>
  );
}
