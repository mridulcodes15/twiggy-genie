"use client";
/** Shows a reply word by word. The whole text is there from the start, so the layout never jumps. */
import { useReducedMotion } from "motion/react";
import { useEffect, useState } from "react";
import { WORD_MS } from "@/lib/useGenie";
import styles from "./StreamedText.module.css";

export function StreamedText({ text }: { text: string }) {
  const words = text.split(" ");
  const [count, setCount] = useState(0);
  const calm = useReducedMotion();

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
