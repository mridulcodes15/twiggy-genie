"use client";
/**
 * The profile. Changes count only after "Save", so nobody switches an allergen off by accident.
 * The location is the exception: "Remove my location" must really remove it, at once.
 */
import { useState } from "react";
import type { Profile } from "@/lib/types";
import type { Genie } from "@/lib/useGenie";
import { ProfileFields } from "./ProfileFields";
import styles from "./ProfilePanel.module.css";

export function ProfilePanel({ genie, onClose, onSignOut }: { genie: Genie; onClose: () => void; onSignOut: () => void }) {
  const [draft, setDraft] = useState(genie.profile);

  function saveLocation(change: Partial<Profile>) {
    genie.saveProfile({ ...genie.profile, ...change });
    setDraft({ ...draft, ...change });
  }

  function save(event: React.FormEvent) {
    event.preventDefault();
    genie.saveProfile(draft);
    onClose();
  }

  return (
    <form className={styles.panel} onSubmit={save}>
      <h2>Your food rules</h2>
      <ProfileFields profile={draft} onChange={setDraft} onLocation={saveLocation} />
      <div className={styles.address}>
        <label htmlFor="address">Address</label>
        <input
          id="address" value={draft.address} maxLength={300} autoComplete="street-address"
          placeholder="Flat, building, street"
          onChange={(event) => setDraft({ ...draft, address: event.target.value })}
        />
      </div>
      <footer>
        <button className="button primary">Save</button>
        <button type="button" className="button quiet" onClick={onSignOut}>
          Sign out
        </button>
      </footer>
    </form>
  );
}
