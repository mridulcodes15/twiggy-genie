/** The safety marks on every dish: veg or not, Jain, allergens. Colour is never the only sign. */
import { allergenLabel } from "@/lib/safety";
import type { Dish, Profile } from "@/lib/types";
import styles from "./Marks.module.css";

const VEG = {
  veg: { label: "Veg", color: "var(--veg)" },
  egg: { label: "Egg", color: "var(--egg)" },
  nonveg: { label: "Non-veg", color: "var(--stop)" },
};

/** The square with a dot that is printed on every food packet in India. */
export function DietMark({ type, withLabel = true }: { type: Dish["vegType"]; withLabel?: boolean }) {
  const { label, color } = VEG[type];
  return (
    <span className={styles.diet} style={{ color }}>
      <span className={styles.square} aria-hidden="true" />
      <span className={withLabel ? undefined : "sr-only"}>{label}</span>
    </span>
  );
}

/** The user's own allergens are filled red and come first. All others are quiet. */
export function Allergens({ dish, profile }: { dish: Dish; profile: Profile }) {
  const mine = (tag: string) => profile.allergens.includes(tag);
  const tags = [...dish.allergens].sort((a, b) => Number(mine(b)) - Number(mine(a)));
  return tags.map((tag) => (
    <span key={tag} className={mine(tag) ? styles.mine : styles.allergen}>
      <span className="sr-only">Contains </span>
      {allergenLabel(tag)}
    </span>
  ));
}

export function Marks({ dish, profile }: { dish: Dish; profile: Profile }) {
  return (
    <div className={styles.row}>
      <DietMark type={dish.vegType} />
      {dish.jain && <span className={styles.jain}>Jain</span>}
      <Allergens dish={dish} profile={profile} />
    </div>
  );
}

export function Spice({ level }: { level: number }) {
  if (level < 3) return null; // mild food needs no warning
  return <span className={styles.spice}>{level >= 4 ? "Very spicy" : "Spicy"}</span>;
}
