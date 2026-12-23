"use client";
/** Where the food goes to. Sharing a location is optional, and nothing is asked before a tap. */
import { useState } from "react";
import { CITIES } from "@/lib/labels";
import { askBrowser } from "@/lib/location";
import type { Genie } from "@/lib/useGenie";
import { Icon } from "./Icons";
import styles from "./LocationPicker.module.css";

type Props = {
  genie: Genie;
  withCities?: boolean; // the welcome screen offers the cities here, the profile already has its own list
};

export function LocationPicker({ genie, withCities = false }: Props) {
  const { user } = genie;
  const located = user.latitude !== null;
  const [asking, setAsking] = useState(false);
  const [message, setMessage] = useState("");
  const [choosing, setChoosing] = useState(false); // the list of cities is open

  async function useMyLocation() {
    setAsking(true);
    setMessage("");
    const place = await askBrowser();

    if (typeof place === "string") {
      setAsking(false);
      setChoosing(true);
      return setMessage(
        place === "refused" ? "That's fine. Just pick your city." : "I couldn't find you just now. Just pick your city.",
      );
    }
    const problem = await genie.shareLocation(place); // the server finds the city, or says that we don't deliver there
    setAsking(false);
    setChoosing(problem !== null);
    setMessage(problem ?? "Got it. Delivery times now start from where you are.");
  }

  async function pickCity(city: string) {
    // An address in the old city would send the food to the wrong place, so a new city starts without one.
    const problem = city === user.city ? null : await genie.saveProfile({ ...user, city, address: "" });
    setChoosing(problem !== null);
    setMessage(problem ?? "");
  }

  async function remove() {
    setMessage((await genie.removeLocation()) ?? "");
  }

  return (
    <div className={styles.picker}>
      <div className={styles.row}>
        <p className={styles.place}>
          <Icon name="pin" size={20} />
          <span>
            {located ? "Your spot in " : "Somewhere in "}
            <strong>{user.city}</strong>
          </span>
        </p>
        {located ? (
          <button type="button" className={styles.link} onClick={remove}>
            Remove my location
          </button>
        ) : (
          <button type="button" className={`button quiet ${styles.use}`} onClick={useMyLocation} disabled={asking}>
            {asking ? "Finding you…" : "Use my location"}
          </button>
        )}
        {withCities && !choosing && !located && (
          <button type="button" className={styles.link} onClick={() => setChoosing(true)}>
            Change city
          </button>
        )}
      </div>
      <p className={styles.message} role="status">
        {message || (!located && `Delivery times are measured from the centre of ${user.city}.`)}
      </p>
      {withCities && choosing && (
        <div className={styles.cities} role="group" aria-label="Pick your city">
          {CITIES.map((city) => (
            <button
              key={city} type="button" onClick={() => pickCity(city)}
              className={styles.city} aria-pressed={city === user.city}
            >
              {city}
            </button>
          ))}
        </div>
      )}
    </div>
  );
}
