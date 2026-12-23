"use client";
/** Dishes to choose from, with their safety marks and an Add button. */
import { useRef } from "react";
import { rupees } from "@/lib/cartMath";
import { findDish, findRestaurant } from "@/lib/mockData";
import { whyNot } from "@/lib/safety";
import type { Genie } from "@/lib/useGenie";
import { DishArt } from "./Art";
import { Icon } from "./Icons";
import { Marks, Spice } from "./Marks";
import styles from "./Dishes.module.css";

export function DishGrid({ dishIds, restaurantId, genie }: { dishIds: string[]; restaurantId: string; genie: Genie }) {
  const place = findRestaurant(restaurantId);
  // Dishes the user can eat come first. The others stay visible, so nobody wonders where they went.
  const blocked = (id: string) => Number(whyNot(findDish(id), genie.profile) !== null);
  const sorted = [...dishIds].sort((a, b) => blocked(a) - blocked(b));
  return (
    <section aria-label={`Dishes at ${place.name}`}>
      <header className={styles.place}>
        <h3>{place.name}</h3>
        <span>
          {place.cuisine} · {place.rating} ★
        </span>
      </header>
      <ul className={styles.grid}>
        {sorted.map((id) => (
          <li key={id}>
            <DishCard dishId={id} genie={genie} />
          </li>
        ))}
      </ul>
    </section>
  );
}

export function DishCard({ dishId, genie }: { dishId: string; genie: Genie }) {
  const art = useRef<HTMLDivElement>(null);
  const dish = findDish(dishId);
  const place = findRestaurant(dish.restaurantId);
  const reason = whyNot(dish, genie.profile);
  const inCart = genie.cart.find((line) => line.dishId === dishId)?.quantity;

  return (
    <article className={reason ? styles.blocked : styles.card}>
      <div className={styles.art} ref={art}>
        <DishArt name={dish.name} cuisine={place.cuisine} />
      </div>
      <div className={styles.info}>
        <h4>
          {dish.name} {dish.variant && <small>{dish.variant}</small>}
        </h4>
        <Marks dish={dish} profile={genie.profile} />
        <p className={styles.facts}>
          {dish.prepMinutes + place.travelMinutes} min <Spice level={dish.spice} />
        </p>
        <div className={styles.buy}>
          <strong>{rupees(dish.price)}</strong>
          {reason ? (
            <span className={styles.reason}>{reason}</span>
          ) : (
            <button
              className={styles.add}
              onClick={() => genie.addDish(dishId, art.current)}
              disabled={genie.sending}
              aria-label={`Add ${dish.name}`}
            >
              <Icon name="plus" size={20} />
              {inCart ? `${inCart} in cart` : "Add"}
            </button>
          )}
        </div>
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
