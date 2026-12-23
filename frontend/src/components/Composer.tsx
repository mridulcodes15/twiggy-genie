"use client";
/** The box at the bottom of the chat, with the user's food rules always in sight above it. */
import { useState } from "react";
import { allergenLabel, DIETS } from "@/lib/labels";
import type { Genie } from "@/lib/useGenie";
import { Icon } from "./Icons";
import styles from "./Composer.module.css";

export function Composer({ genie, onEditFood }: { genie: Genie; onEditFood: () => void }) {
  const [text, setText] = useState("");
  const { user, busy } = genie;

  function submit(event: React.FormEvent) {
    event.preventDefault(); // Enter in the box ends up here too
    if (busy || !text.trim()) return;
    genie.send(text);
    setText("");
  }

  return (
    <div className={styles.area}>
      <button className={styles.rules} onClick={onEditFood}>
        <span className="sr-only">Your food rules: </span>
        <span className={styles.diet}>{DIETS.find((diet) => diet.value === user.diet)?.label}</span>
        {user.allergens.map((tag) => (
          <span key={tag} className={styles.never}>
            <Icon name="stop" size={14} /> {allergenLabel(tag)}
          </span>
        ))}
        <span className={styles.edit}>Edit</span>
      </button>
      <form className={styles.box} onSubmit={submit}>
        <label className="sr-only" htmlFor="message">
          What would you like to eat?
        </label>
        <input
          id="message"
          value={text}
          onChange={(event) => setText(event.target.value)}
          placeholder="What would you like to eat?"
          autoComplete="off"
          maxLength={1000}
          enterKeyHint="send"
        />
        <button className={styles.send} disabled={busy || !text.trim()} aria-label="Send">
          <Icon name="send" size={24} />
        </button>
      </form>
    </div>
  );
}
