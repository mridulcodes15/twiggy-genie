/** The safety marks on every dish: veg or not, Jain, allergens. Colour is never the only sign. */
import { allergenLabel } from "@/lib/labels";
import type { MenuDish, VegType } from "@/lib/types";
import styles from "./Marks.module.css";

const VEG = {
  veg: { label: "Veg", color: "var(--veg)" },
  egg: { label: "Egg", color: "var(--egg)" },
  nonveg: { label: "Non-veg", color: "var(--stop)" },
};

/** The square with a dot that is printed on every food packet in India. */
export function DietMark({ type, withLabel = true }: { type: VegType; withLabel?: boolean }) {
  const { label, color } = VEG[type];
  return (
    <span className={styles.diet} style={{ color }}>
      <span className={styles.square} aria-hidden="true" />
      <span className={withLabel ? undefined : "sr-only"}>{label}</span>
    </span>
  );
}

export function Marks({ dish }: { dish: Pick<MenuDish, "veg_type" | "jain_friendly" | "allergens"> }) {
  return (
    <div className={styles.row}>
      <DietMark type={dish.veg_type} />
      {dish.jain_friendly && <span className={styles.jain}>Jain</span>}
      {dish.allergens.map((tag) => (
        <span key={tag} className={styles.allergen}>
          <span className="sr-only">Contains </span>
          {allergenLabel(tag)}
        </span>
      ))}
    </div>
  );
}

/** The same words as Genie uses: see SPICE_WORDS in app/agent.py. */
export function Spice({ level }: { level: number }) {
  if (level < 4) return null; // milder food needs no warning
  return <span className={styles.spice}>{level === 5 ? "Very spicy" : "Spicy"}</span>;
}
