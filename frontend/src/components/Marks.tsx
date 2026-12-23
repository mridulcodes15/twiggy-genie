/** The safety marks on every dish: veg or not, Jain, allergens. Colour is never the only sign. */
import { allergenLabel, LONG_WAIT, SPICE_WORDS } from "@/lib/labels";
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
      {dish.allergens.length > 0 && (
        <span className={styles.allergen}>Contains {dish.allergens.map((tag) => allergenLabel(tag).toLowerCase()).join(", ")}</span>
      )}
    </div>
  );
}

export function Spice({ level }: { level: number }) {
  return <span className={level >= 4 ? styles.spice : undefined}>{SPICE_WORDS[level]}</span>;
}

/** A delivery time. A long one stands out, in words and not only in colour. */
export function Minutes({ value }: { value: number | null }) {
  if (value === null) return <span>No delivery to you</span>;
  return value > LONG_WAIT ? <span className={styles.long}>{value} min, long wait</span> : <span>{value} min</span>;
}
