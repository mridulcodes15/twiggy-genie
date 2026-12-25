"use client";
/** "What do you eat?" and the allergies. The start of the demo, the sign-up and the app use the same one. */
import { useState } from "react";
import { ALLERGENS, DIETS } from "@/lib/labels";
import type { Diet } from "@/lib/types";
import { Icon } from "./Icons";
import styles from "./FoodPicker.module.css";

type Props = {
  diet: Diet | null; // null: not chosen yet. Nothing is preselected.
  allergens: string[];
  unknown?: string[]; // allergens that the menus say nothing about, as the server found out
  onDiet: (diet: Diet) => void;
  onAllergen: (word: string, avoid: boolean) => void;
};

export function FoodPicker({ diet, allergens, unknown = [], onDiet, onAllergen }: Props) {
  const [other, setOther] = useState("");
  const own = allergens.filter((word) => !ALLERGENS.some(({ tag }) => tag === word)); // typed by hand
  const boxes = [...ALLERGENS, ...own.map((word) => ({ tag: word, label: word }))];

  function addOther() {
    const word = other.trim().toLowerCase();
    if (word && !allergens.includes(word)) onAllergen(word, true);
    setOther("");
  }

  return (
    <div className={styles.fields}>
      <fieldset>
        <legend className="sr-only">What do you eat?</legend>
        <div className={styles.diets}>
          {DIETS.map(({ value, label, hint }) => (
            <label key={value} className={styles.diet}>
              <input type="radio" name="diet" checked={diet === value} onChange={() => onDiet(value)} />
              <strong>{label}</strong>
              <span>{hint}</span>
            </label>
          ))}
        </div>
      </fieldset>

      <fieldset>
        <legend>
          Any allergies? <small>Optional</small>
        </legend>
        <div className={styles.chips}>
          {boxes.map(({ tag, label }) => {
            const avoid = allergens.includes(tag);
            return (
              <label key={tag} className={styles.allergen}>
                <input type="checkbox" checked={avoid} onChange={() => onAllergen(tag, !avoid)} />
                {avoid && <Icon name="stop" size={17} />}
                {label}
              </label>
            );
          })}
        </div>
        <div className={styles.other}>
          <input
            type="text" value={other} placeholder="Something else" aria-label="Another allergen" maxLength={40}
            onChange={(event) => setOther(event.target.value)}
            onBlur={addOther} // a typed allergy counts, also without a tap on "Add"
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
    </div>
  );
}
