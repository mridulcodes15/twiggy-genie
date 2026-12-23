"use client";
/** Where the food goes to. Sharing a location is optional, and nothing is asked before a tap. */
import { useState } from "react";
import { askBrowser, CITIES, nearestCity } from "@/lib/location";
import type { Profile } from "@/lib/types";
import { Icon } from "./Icons";
import styles from "./LocationPicker.module.css";

type Props = {
  profile: Profile;
  onChange: (change: Partial<Profile>) => void;
  withCities?: boolean; // the welcome screen offers the cities here, the profile already has its own list
};

export function LocationPicker({ profile, onChange, withCities = false }: Props) {
  const [asking, setAsking] = useState(false);
  const [message, setMessage] = useState("");
  const [choosing, setChoosing] = useState(false); // the list of cities is open

  /** An address in the old city would send the food to the wrong place, so a new city starts without one. */
  const moveTo = (city: string) => (city === profile.city ? { city } : { city, address: "" });

  async function useMyLocation() {
    setAsking(true);
    setMessage("");
    const place = await askBrowser();
    setAsking(false);

    if (typeof place === "string") {
      setChoosing(true);
      return setMessage(
        place === "refused" ? "That's fine. Just pick your city." : "I couldn't find you just now. Just pick your city.",
      );
    }
    const city = nearestCity(place);
    if (!city) {
      setChoosing(true);
      return setMessage("We don't deliver there yet. Want food in one of these cities?");
    }
    setChoosing(false);
    onChange({ ...moveTo(city), location: place });
    setMessage(
      city === profile.city
        ? "Got it. Delivery times now start from where you are."
        : `You're in ${city}. Add your ${city} address in your profile.`,
    );
  }

  function pickCity(city: string) {
    onChange({ ...moveTo(city), ...(city !== profile.city && { location: null }) });
    setChoosing(false);
    setMessage("");
  }

  function remove() {
    onChange({ location: null });
    setMessage("Location removed. Times are now from the city centre.");
  }

  return (
    <div className={styles.picker}>
      <div className={styles.row}>
        <p className={styles.place}>
          <Icon name="pin" size={20} />
          <span>
            {profile.location ? "Your spot in " : "Somewhere in "}
            <strong>{profile.city}</strong>
          </span>
        </p>
        {profile.location ? (
          <button type="button" className={styles.link} onClick={remove}>
            Remove my location
          </button>
        ) : (
          <button type="button" className={`button quiet ${styles.use}`} onClick={useMyLocation} disabled={asking}>
            {asking ? "Finding you…" : "Use my location"}
          </button>
        )}
        {withCities && !choosing && !profile.location && (
          <button type="button" className={styles.link} onClick={() => setChoosing(true)}>
            Change city
          </button>
        )}
      </div>
      <p className={styles.message} role="status">
        {message}
      </p>
      {withCities && choosing && (
        <div className={styles.cities} role="group" aria-label="Pick your city">
          {CITIES.map((city) => (
            <button
              key={city} type="button" onClick={() => pickCity(city)}
              className={styles.city} aria-pressed={city === profile.city}
            >
              {city}
            </button>
          ))}
        </div>
      )}
    </div>
  );
}
