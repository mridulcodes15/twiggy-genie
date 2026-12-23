"use client";
/** Diet, allergens, city and budget. The sign-up and the profile panel use the same fields. */
import { useState } from "react";
import { rupees } from "@/lib/cartMath";
import { CITIES } from "@/lib/location";
import { ALLERGENS, DIETS, unknownAllergens } from "@/lib/safety";
import type { Profile } from "@/lib/types";
import { Icon } from "./Icons";
import { LocationPicker } from "./LocationPicker";
import styles from "./ProfileFields.module.css";

type Props = {
  profile: Profile;
  onChange: (profile: Profile) => void;
  onLocation?: (change: Partial<Profile>) => void; // left out while signing up: the next screen offers it
};

export function ProfileFields({ profile, onChange, onLocation }: Props) {
  const [other, setOther] = useState("");
  const set = (change: Partial<Profile>) => onChange({ ...profile, ...change });
  const unknown = unknownAllergens(profile);

  const toggle = (tag: string) =>
    set({
      allergens: profile.allergens.includes(tag)
        ? profile.allergens.filter((t) => t !== tag)
        : [...profile.allergens, tag],
    });

  function addOther() {
    const word = other.trim().toLowerCase();
    if (word && !profile.allergens.includes(word)) toggle(word);
    setOther("");
  }

  return (
    <div className={styles.fields}>
      <fieldset>
        <legend>What do you eat?</legend>
        <div className={styles.diets}>
          {DIETS.map((diet) => (
            <label key={diet.value} className={styles.diet}>
              <input
                type="radio" name="diet" checked={profile.diet === diet.value}
                onChange={() => set({ diet: diet.value })}
              />
              <strong>{diet.label}</strong>
              <span>{diet.hint}</span>
            </label>
          ))}
        </div>
      </fieldset>

      <fieldset>
        <legend>What should never reach you?</legend>
        <div className={styles.chips}>
          {ALLERGENS.map(({ tag, label }) => (
            <label key={tag} className={styles.allergen}>
              <input type="checkbox" checked={profile.allergens.includes(tag)} onChange={() => toggle(tag)} />
              {profile.allergens.includes(tag) && <Icon name="stop" size={17} />}
              {label}
            </label>
          ))}
          {unknown.map((word) => (
            <label key={word} className={styles.allergen}>
              <input type="checkbox" checked onChange={() => toggle(word)} />
              <Icon name="stop" size={17} />
              {word}
            </label>
          ))}
        </div>
        <div className={styles.other}>
          <input
            type="text" value={other} placeholder="Something else" aria-label="Another allergen"
            onChange={(event) => setOther(event.target.value)}
            onKeyDown={(event) => {
              if (event.key !== "Enter") return;
              event.preventDefault(); // add the word, do not send the form
              addOther();
            }}
          />
          <button type="button" className="button quiet" onClick={addOther} disabled={!other.trim()}>
            Add
          </button>
        </div>
        {unknown.length > 0 && (
          <p className={styles.careful} role="status">
            Menus don't list {unknown.join(" or ")}, so we can't promise any dish is safe. We'll hold every dish back
            while this is on.
          </p>
        )}
      </fieldset>

      <fieldset>
        <legend>Where are you?</legend>
        {onLocation && (
          <div className={styles.location}>
            <LocationPicker profile={profile} onChange={onLocation} />
          </div>
        )}
        <div className={styles.chips}>
          {CITIES.map((city) => (
            <label key={city} className={styles.city}>
              <input
                type="radio" name="city" checked={profile.city === city}
                onChange={() => set({ city, location: null })} // a location in the old city no longer helps
              />
              {city}
            </label>
          ))}
        </div>
      </fieldset>

      <div className={styles.budget}>
        <label htmlFor="budget">Usual budget per order</label>
        <output htmlFor="budget" className="numbers">{rupees(profile.budget)}</output>
        <input
          id="budget" type="range" min={100} max={2000} step={50} value={profile.budget}
          onChange={(event) => set({ budget: Number(event.target.value) })}
          style={{ "--filled": `${((profile.budget - 100) / 1900) * 100}%` } as React.CSSProperties}
        />
        <p>I'll tell you when an order goes over. It won't stop you.</p>
      </div>
    </div>
  );
}
