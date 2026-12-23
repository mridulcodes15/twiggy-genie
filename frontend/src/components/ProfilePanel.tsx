"use client";
/**
 * The profile. Changes count only after "Save", so nobody switches an allergen off by accident.
 * The location is the exception: "Remove my location" must really remove it, at once.
 */
import { useState } from "react";
import type { Genie } from "@/lib/useGenie";
import { LocationPicker } from "./LocationPicker";
import { ProfileFields } from "./ProfileFields";
import styles from "./ProfilePanel.module.css";

export function ProfilePanel({ genie, onClose, onSignOut }: { genie: Genie; onClose: () => void; onSignOut: () => void }) {
  const { user } = genie;
  const [draft, setDraft] = useState(user);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Sharing a location can change the city, and with it the address. The draft follows.
  const [place, setPlace] = useState(user.city);
  if (place !== user.city) {
    setPlace(user.city);
    setDraft({ ...draft, city: user.city, address: user.address });
  }

  async function save(event: React.FormEvent) {
    event.preventDefault();
    setSaving(true);
    const problem = await genie.saveProfile(draft);
    setSaving(false);
    if (problem) setError(problem);
    else onClose();
  }

  return (
    <form className={styles.panel} onSubmit={save}>
      <h2>Your food rules</h2>
      <ProfileFields profile={draft} onChange={(change) => setDraft({ ...draft, ...change })}>
        <LocationPicker genie={genie} />
      </ProfileFields>
      <div className={styles.address}>
        <label htmlFor="address">Address</label>
        <input
          id="address" value={draft.address} maxLength={300} autoComplete="street-address"
          placeholder="Flat, building, street"
          onChange={(event) => setDraft({ ...draft, address: event.target.value })}
        />
      </div>
      {error && <p role="alert">{error}</p>}
      <footer>
        <button className="button primary" disabled={saving}>
          {saving ? "Saving…" : "Save"}
        </button>
        <button type="button" className="button quiet" onClick={onSignOut}>
          Sign out
        </button>
      </footer>
    </form>
  );
}
