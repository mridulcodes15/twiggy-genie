"use client";
/** "Where are you?" A button for the location, and our cities. Nothing is guessed, and the browser asks only after a tap. */
import { useState } from "react";
import { CITIES } from "@/lib/labels";
import { askBrowser } from "@/lib/location";
import type { Location } from "@/lib/types";
import { Icon } from "./Icons";
import styles from "./PlacePicker.module.css";

type Props = {
  city?: string; // the one in use, if there is one already
  /** Both answer with what went wrong, or null. */
  onCity: (city: string) => Promise<string | null>;
  onLocation: (location: Location) => Promise<string | null>;
};

export function PlacePicker({ city, onCity, onLocation }: Props) {
  const [busy, setBusy] = useState<"finding" | "saving" | null>(null);
  const [message, setMessage] = useState("");

  async function useMyLocation() {
    setBusy("finding");
    setMessage("");
    const place = await askBrowser();
    if (place === "refused") setMessage("No problem, I don't need it. Just pick your city.");
    else if (place === "failed") setMessage("I couldn't find you just now. Just pick your city.");
    else setMessage((await onLocation(place)) ?? ""); // the server finds the city, or says that we don't deliver there
    setBusy(null);
  }

  async function pick(city: string) {
    setBusy("saving");
    setMessage((await onCity(city)) ?? "");
    setBusy(null);
  }

  return (
    <div className={styles.picker}>
      <button type="button" className={`button primary ${styles.use}`} onClick={useMyLocation} disabled={busy !== null}>
        <Icon name="pin" size={22} /> {busy === "finding" ? "Finding you…" : "Use my location"}
      </button>
      <p className={styles.message} role="status">{message}</p>
      <p className={styles.or} id="or-city">or pick your city</p>
      <div className={styles.cities} role="group" aria-labelledby="or-city">
        {CITIES.map((name) => (
          <button
            key={name} type="button" className={styles.city} onClick={() => pick(name)}
            aria-pressed={city ? name === city : undefined} disabled={busy !== null}
          >
            {name}
          </button>
        ))}
      </div>
    </div>
  );
}
