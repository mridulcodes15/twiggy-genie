"use client";
/** Dishes to choose from, with their safety marks and an Add button. */
import { useRef } from "react";
import { rupees, splitName } from "@/lib/labels";
import type { MenuDish, Restaurant } from "@/lib/types";
import type { Genie } from "@/lib/useGenie";
import { DishArt } from "./Art";
import { Icon } from "./Icons";
import { Marks, Spice } from "./Marks";
import styles from "./Dishes.module.css";

export function DishGrid({ dishes, place, genie }: { dishes: MenuDish[]; place: Restaurant; genie: Genie }) {
  // Dishes the user can eat come first. The others stay visible, so nobody wonders where they went.
  const sorted = [...dishes].sort((a, b) => Number(b.allowed) - Number(a.allowed));
  return (
    <section aria-label={`Dishes at ${place.name}`}>
      <header className={styles.place}>
        <h3>{place.name}</h3>
        <span>
          {place.cuisine} · {place.rating} ★
        </span>
      </header>
      <ul className={styles.grid}>
        {sorted.map((dish) => (
          <li key={dish.id}>
            <DishCard dish={dish} place={place} genie={genie} />
          </li>
        ))}
      </ul>
    </section>
  );
}

function DishCard({ dish, place, genie }: { dish: MenuDish; place: Restaurant; genie: Genie }) {
  const art = useRef<HTMLDivElement>(null);
  const { name, variant } = splitName(dish.name);
  const inCart = genie.cart.items.find((line) => line.dish_id === dish.id)?.quantity;

  return (
    <article className={dish.allowed ? styles.card : styles.blocked}>
      <div className={styles.art} ref={art}>
        <DishArt name={name} cuisine={place.cuisine} />
      </div>
      <div className={styles.info}>
        <h4>
          {name} {variant && <small>{variant}</small>}
        </h4>
        <Marks dish={dish} />
        <p className={styles.facts}>
          {dish.eta_minutes} min <Spice level={dish.spice_level} />
        </p>
        <div className={styles.buy}>
          <strong>{rupees(dish.price)}</strong>
          {dish.allowed && (
            <button
              className={styles.add}
              onClick={() => genie.addDish(dish, place, art.current)}
              disabled={genie.changing}
              aria-label={`Add ${dish.name}`}
            >
              <Icon name="plus" size={20} />
              {inCart ? `${inCart} in cart` : "Add"}
            </button>
          )}
        </div>
        {dish.reason && <p className={styles.reason}>{dish.reason}</p>}
      </div>
    </article>
  );
}

/** Grey shapes in the same places, while the menu is on its way. */
export function DishSkeletons() {
  return (
    <div aria-label="Loading dishes" role="status">
      <div className={`${styles.bone} ${styles.boneTitle}`} />
      <div className={styles.grid}>
        {[1, 2, 3, 4].map((n) => (
          <div key={n} className={styles.card}>
            <div className={`${styles.art} ${styles.bone}`} />
            <div className={styles.info}>
              <div className={styles.bone} style={{ width: "80%", height: 20 }} />
              <div className={styles.bone} style={{ width: "55%", height: 18 }} />
              <div className={styles.bone} style={{ width: "100%", height: 44, marginTop: "auto" }} />
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
