"use client";
/** Where the food goes. A tap on a city changes it at once, and never touches the food choice. */
import { useState } from "react";
import type { Genie } from "@/lib/useGenie";
import { PlacePicker } from "./PlacePicker";
import styles from "./Panels.module.css";

export function PlacePanel({ genie }: { genie: Genie }) {
  const { user } = genie;
  const [address, setAddress] = useState(user.address);
  const [error, setError] = useState<string | null>(null);

  async function then(change: Promise<string | null>) {
    const problem = await change;
    if (!problem) genie.closePanel();
    return problem;
  }

  async function saveAddress(event: React.FormEvent) {
    event.preventDefault();
    setError(await then(genie.changeProfile({ address: address.trim() })));
  }

  return (
    <div className={styles.panel}>
      <h2>Where are you?</h2>
      {user.latitude !== null && (
        <p className={styles.located}>
          I use your location in {user.city} for delivery times.
          <button type="button" className={styles.link} onClick={() => void genie.removeLocation().then(setError)}>
            Remove my location
          </button>
        </p>
      )}
      <PlacePicker
        city={user.city}
        onCity={(city) => then(city === user.city ? Promise.resolve(null) : genie.changeProfile({ city }))}
        onLocation={(location) => then(genie.shareLocation(location))}
      />
      <form className={styles.address} onSubmit={saveAddress}>
        <label htmlFor="address">Address in {user.city}</label>
        <input
          id="address" value={address} maxLength={300} autoComplete="street-address" placeholder="Flat, building, street"
          onChange={(event) => setAddress(event.target.value)}
        />
        <button className="button quiet" disabled={address.trim() === user.address}>Save address</button>
      </form>
      {error && <p role="alert">{error}</p>}
    </div>
  );
}
