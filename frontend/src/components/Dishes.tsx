"use client";
/** Dishes to choose from, with their safety marks and an Add button. */
import { useRef, useState } from "react";
import { byName, DIETS, plainReason, rupees, SPICE_WORDS, splitName } from "@/lib/labels";
import type { MenuDish, Restaurant, User } from "@/lib/types";
import type { Genie } from "@/lib/useGenie";
import { DishArt } from "./Art";
import { Icon } from "./Icons";
import { Marks, Minutes, Spice } from "./Marks";
import styles from "./Dishes.module.css";

export function DishGrid({ dishes, place, genie }: { dishes: MenuDish[]; place: Restaurant; genie: Genie }) {
  if (place.city !== genie.user.city) {
    return <p className={styles.nothing}>{place.name} is in {place.city}, so it can't deliver to {genie.user.city}.</p>;
  }
  const available = byName(dishes.filter((dish) => dish.allowed));
  const blocked = byName(dishes.filter((dish) => !dish.allowed));
  return (
    <section aria-label={`Dishes at ${place.name}`}>
      <header className={styles.place}>
        <h3>{place.name}</h3>
        <span>
          {place.cuisine} · {place.rating} ★
        </span>
      </header>
      {available.length === 0 && <p className={styles.nothing}>Nothing here fits your food rules.</p>}
      <ul className={styles.grid}>
        {available.map((options) => (
          <li key={options[0].id}>
            <DishCard options={options} place={place} genie={genie} />
          </li>
        ))}
      </ul>
      {blocked.length > 0 && <Hidden blocked={blocked} user={genie.user} />}
    </section>
  );
}

/** What the user can't have: one line, and the reasons after a tap. So nobody wonders where a dish went. */
function Hidden({ blocked, user }: { blocked: MenuDish[][]; user: User }) {
  const choice = `food choice (${DIETS.find(({ value }) => value === user.diet)!.label})`;
  const why = user.allergens.length === 0 ? choice : user.diet === "nonveg" ? "allergies" : `${choice} and allergies`;
  return (
    <details className={styles.hidden}>
      <summary>
        {blocked.length} {blocked.length === 1 ? "dish" : "dishes"} hidden for your {why}
        <Icon name="down" size={18} />
      </summary>
      <ul>
        {blocked.map(([dish]) => (
          <li key={dish.id}>
            <strong>{dish.name}</strong>
            <span>{dish.reason && plainReason(dish.reason)}</span>
          </li>
        ))}
      </ul>
    </details>
  );
}

/** One dish. If the restaurant has it for several prices or times, these are options to choose from. */
function DishCard({ options, place, genie }: { options: MenuDish[]; place: Restaurant; genie: Genie }) {
  const art = useRef<HTMLDivElement>(null);
  const [chosen, setChosen] = useState(options[0].id); // the cheapest one
  const dish = options.find((option) => option.id === chosen) ?? options[0];
  const { name, variant } = splitName(dish.name);
  const spiceDiffers = new Set(options.map((option) => SPICE_WORDS[option.spice_level])).size > 1;
  const inCart = genie.cart.items.find((line) => line.dish_id === dish.id)?.quantity;

  return (
    <article className={styles.card}>
      <div className={styles.art} ref={art}>
        <DishArt name={name} cuisine={place.cuisine} />
      </div>
      <div className={styles.info}>
        <h4>
          {name} {variant && <small>{variant}</small>}
        </h4>
        <Marks dish={dish} />
        {options.length > 1 && (
          <fieldset className={styles.options}>
            <legend className="sr-only">Options for {dish.name}</legend>
            {options.map((option) => (
              <label key={option.id}>
                <input
                  type="radio" name={`option-${options[0].id}`} checked={option.id === dish.id}
                  onChange={() => setChosen(option.id)}
                />
                {rupees(option.price)} · {option.eta_minutes} min
                {spiceDiffers && ` · ${SPICE_WORDS[option.spice_level].toLowerCase()}`}
              </label>
            ))}
          </fieldset>
        )}
        <p className={styles.facts}>
          <Minutes value={dish.eta_minutes} /> <span>{dish.rating} ★</span>{" "}
          {!spiceDiffers && <Spice level={dish.spice_level} />}
        </p>
        <div className={styles.buy}>
          <strong>{rupees(dish.price)}</strong>
          <button
            className={styles.add}
            onClick={() => genie.addDish(dish, place, art.current)}
            disabled={genie.changing}
            aria-label={`Add ${dish.name}, ${rupees(dish.price)}`}
          >
            <Icon name="plus" size={20} />
            {inCart ? `${inCart} in cart` : "Add"}
          </button>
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
