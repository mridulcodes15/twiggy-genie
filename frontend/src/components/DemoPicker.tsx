"use client";
/** Three ready-made people. One tap on a card starts the demo, with nothing to fill in. */
import { motion } from "motion/react";
import { PRESETS } from "@/lib/demo";
import { allergenLabel, rupees } from "@/lib/labels";
import { DishArt } from "./Art";
import { Icon } from "./Icons";
import { DietMark } from "./Marks";
import styles from "./DemoPicker.module.css";

export function DemoPicker({ onPick, disabled }: { onPick: (preset: string) => void; disabled: boolean }) {
  return (
    <ul className={styles.list}>
      {PRESETS.map(({ id, title, dish, cuisine, ...profile }, i) => (
        <motion.li
          key={id}
          initial={{ opacity: 0, y: 16 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.28, delay: i * 0.06 }}
        >
          <button type="button" className={styles.card} onClick={() => onPick(id)} disabled={disabled}>
            <span className={styles.art}>
              <DishArt name={dish} cuisine={cuisine} />
            </span>
            <span className={styles.text}>
              <strong>
                {title} <DietMark type={profile.diet === "nonveg" ? "nonveg" : "veg"} withLabel={false} />
              </strong>
              <span>
                {profile.city} · {rupees(profile.budget)} budget
              </span>
              {profile.allergens.length === 0 ? (
                <span>No allergies</span>
              ) : (
                <span className={styles.never}>
                  <Icon name="stop" size={15} /> Never {profile.allergens.map(allergenLabel).join(", ").toLowerCase()}
                </span>
              )}
            </span>
          </button>
        </motion.li>
      ))}
    </ul>
  );
}
