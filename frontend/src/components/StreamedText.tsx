"use client";
/**
 * Shows a reply word by word, at an even speed however the network delivers it. The text can still grow.
 * Words that are here but not shown yet already take their space, so the layout does not jump.
 */
import { useReducedMotion } from "motion/react";
import { useEffect, useState } from "react";
import styles from "./StreamedText.module.css";

const WORD_MS = 35;

export function StreamedText({ text, atOnce = false }: { text: string; atOnce?: boolean }) {
  const words = text.replaceAll("**", "").split(" "); // some models write **bold**, although they are told not to
  const [count, setCount] = useState(0);
  const calm = useReducedMotion() || atOnce;

  useEffect(() => {
    if (count >= words.length) return; // everything is on screen
    const timer = setTimeout(() => setCount(count + 1), WORD_MS);
    return () => clearTimeout(timer);
  }, [count, words.length]);

  return (
    <p className={styles.reply}>
      {words.map((word, i) => (
        <span key={i} className={calm || i < count ? styles.shown : styles.hidden}>
          {word}{" "}
        </span>
      ))}
    </p>
  );
}
