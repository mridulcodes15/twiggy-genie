"use client";
/** The empty chat: up to four things to tap that suit this user, and the best places that are open. */
import { motion } from "motion/react";
import { splitName } from "@/lib/labels";
import type { Genie } from "@/lib/useGenie";
import { DishArt } from "./Art";
import { Places } from "./Places";
import styles from "./Welcome.module.css";

export function Welcome({ genie }: { genie: Genie }) {
  const { welcome } = genie;
  return (
    <div className={styles.welcome}>
      <h2 className={styles.title}>What are you hungry for?</h2>
      <ul className={styles.chips}>
        {welcome?.suggestions.map(({ text, dish, cuisine }, i) => (
          <motion.li
            key={text}
            initial={{ opacity: 0, y: 18 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.3, delay: i * 0.06 }}
          >
            <button className={styles.chip} onClick={() => genie.send(text)}>
              <span className={styles.chipArt}>
                <DishArt name={splitName(dish).name} cuisine={cuisine} />
              </span>
              {text}
            </button>
          </motion.li>
        ))}
      </ul>

      <Places genie={genie} />
    </div>
  );
}
