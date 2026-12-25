"use client";
/** The open restaurants for this place and this food choice: a few first, and all of them after a tap. */
import { useState } from "react";
import { DIETS, rupees, splitName } from "@/lib/labels";
import { SORTS, type Sort, sorted } from "@/lib/places";
import type { Genie } from "@/lib/useGenie";
import { DishArt } from "./Art";
import { Minutes } from "./Marks";
import { FoodButton } from "./Notices";
import styles from "./Places.module.css";

const FEW = 4;

export function Places({ genie }: { genie: Genie }) {
  const { user, welcome } = genie;
  const [all, setAll] = useState(false);
  const [sort, setSort] = useState<Sort>("match");
  if (!welcome) return <p className={styles.looking} role="status">Looking around {user.city}…</p>;

  const { restaurants, note } = welcome.places;
  if (restaurants.length === 0) { // not "0 places in Pune": the reason is the user's own allergies, and not Pune
    return (
      <section className={styles.section} aria-label="Restaurants">
        <p className={styles.note}>{note ?? `Nothing in ${user.city} fits your food choice and allergies right now.`}</p>
        <FoodButton genie={genie} />
      </section>
    );
  }
  // Only what the list is about. Never "Jain food in Pune", as if Pune had nothing else.
  const choice = user.diet === "nonveg" ? "" : ` with ${DIETS.find(({ value }) => value === user.diet)!.label} dishes`;
  return (
    <section className={styles.section} aria-label="Restaurants">
      <h3 className={styles.title}>
        {restaurants.length} {restaurants.length === 1 ? "place" : "places"}{choice} open in {user.city}
      </h3>
      <div className={styles.sort}>
        <label>
          Sort by{" "}
          <select value={sort} onChange={(event) => setSort(event.target.value as Sort)}>
            {SORTS.map(({ value, label }) => <option key={value} value={value}>{label}</option>)}
          </select>
        </label>
        <span>{SORTS.find(({ value }) => value === sort)!.hint}</span>
      </div>
      <ul className={styles.places}>
        {sorted(restaurants, sort).slice(0, all ? undefined : FEW).map((place) => (
          <li key={place.id}>
            <button className={styles.place} onClick={() => genie.openMenu(place)}>
              <span className={styles.placeArt}>
                <DishArt name={splitName(place.dishes[0].name).name} cuisine={place.cuisine} />
              </span>
              <strong>{place.name}</strong>
              <span>{place.cuisine}</span>
              <span>from <Minutes value={place.eta_minutes} /></span>
              <span>about {rupees(place.typical_price)} a dish</span>
              <span className={styles.rating}>
                {place.rating} <span aria-hidden="true">★</span>
                <span className="sr-only">out of 5</span>
              </span>
            </button>
          </li>
        ))}
      </ul>
      {!all && restaurants.length > FEW && (
        <button className={`button quiet ${styles.more}`} onClick={() => setAll(true)}>
          Show all {restaurants.length}
        </button>
      )}
    </section>
  );
}
