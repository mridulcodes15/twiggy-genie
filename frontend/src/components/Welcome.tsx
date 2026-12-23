"use client";
/** The empty chat: up to four things to tap that suit this user, and the best places that are open. */
import { motion } from "motion/react";
import { splitName } from "@/lib/labels";
import type { Genie } from "@/lib/useGenie";
import { DishArt } from "./Art";
import { LocationPicker } from "./LocationPicker";
import { Minutes } from "./Marks";
import styles from "./Welcome.module.css";

const PLACES = 4;

export function Welcome({ genie }: { genie: Genie }) {
  const { user, welcome } = genie;
  return (
    <div className={styles.welcome}>
      <h2 className={styles.title}>What are you hungry for?</h2>
      <div className={styles.location}>
        <LocationPicker withCities genie={genie} />
      </div>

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

      {welcome && <h3 className={styles.subtitle}>Open now in {user.city}</h3>}
      {welcome?.places.note && <p className={styles.note}>{welcome.places.note}</p>}
      <ul className={styles.places}>
        {welcome?.places.restaurants.slice(0, PLACES).map((place) => (
          <li key={place.id}>
            <button className={styles.place} onClick={() => genie.openMenu(place)}>
              <span className={styles.placeArt}>
                <DishArt name={splitName(place.dishes[0].name).name} cuisine={place.cuisine} />
              </span>
              <strong>{place.name}</strong>
              <span>{place.cuisine}</span>
              <span>from <Minutes value={place.eta_minutes} /></span>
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
