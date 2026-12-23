"use client";
/** The empty chat: four things to tap, and the places that are open. */
import { motion } from "motion/react";
import { findDish, DISHES, findRestaurant, RESTAURANTS } from "@/lib/mockData";
import { SUGGESTIONS } from "@/lib/script";
import type { Genie } from "@/lib/useGenie";
import { DishArt } from "./Art";
import { LocationPicker } from "./LocationPicker";
import styles from "./Welcome.module.css";

/** The dish on the picture of each restaurant. */
const KNOWN_FOR: Record<string, string> = {
  R017: "Dal Makhani",
  R029: "Masala Dosa",
  R107: "Veg Hakka Noodles",
  R047: "Gulab Jamun",
};

export function Welcome({ genie }: { genie: Genie }) {
  return (
    <div className={styles.welcome}>
      <h2 className={styles.title}>What are you hungry for?</h2>
      <div className={styles.location}>
        <LocationPicker
          withCities
          profile={genie.profile}
          onChange={(change) => genie.saveProfile({ ...genie.profile, ...change })}
        />
      </div>

      <ul className={styles.chips}>
        {SUGGESTIONS.map(({ text, dish }, i) => {
          const sample = findDish(DISHES.find((d) => d.name === dish)!.id);
          return (
            <motion.li
              key={text}
              initial={{ opacity: 0, y: 18 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.3, delay: i * 0.06 }}
            >
              <button className={styles.chip} onClick={() => genie.send(text)}>
                <span className={styles.chipArt}>
                  <DishArt name={dish} cuisine={findRestaurant(sample.restaurantId).cuisine} />
                </span>
                {text}
              </button>
            </motion.li>
          );
        })}
      </ul>

      <h3 className={styles.subtitle}>Open now in {genie.profile.city}</h3>
      <ul className={styles.places}>
        {RESTAURANTS.map((place) => (
          <li key={place.id}>
            <button className={styles.place} onClick={() => genie.send(`Show me the menu at ${place.name}`)}>
              <span className={styles.placeArt}>
                <DishArt name={KNOWN_FOR[place.id]} cuisine={place.cuisine} />
              </span>
              <strong>{place.name}</strong>
              <span>{place.cuisine}</span>
              <span className={styles.rating}>
                {place.rating} <span aria-hidden="true">★</span>
                <span className="sr-only">out of 5</span>
              </span>
            </button>
          </li>
        ))}
      </ul>
    </div>
  );
}
