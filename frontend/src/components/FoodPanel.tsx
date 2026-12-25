"use client";
/** What the user eats. A tap counts at once, and never touches the city. Only this panel can loosen a diet or remove an allergy. */
import { useState } from "react";
import type { Genie } from "@/lib/useGenie";
import { FoodPicker } from "./FoodPicker";
import styles from "./Panels.module.css";

export function FoodPanel({ genie }: { genie: Genie }) {
  const { user } = genie;
  const [error, setError] = useState<string | null>(null);
  return (
    <div className={styles.panel}>
      <h2>What do you eat?</h2>
      <FoodPicker
        diet={user.diet} allergens={user.allergens} unknown={user.unknown_allergens}
        onDiet={async (diet) => {
          const problem = await genie.changeProfile({ diet });
          setError(problem);
          if (!problem) genie.closePanel();
        }}
        onAllergen={async (word, avoid) => setError(await genie.changeAllergen(word, avoid))}
      />
      {error && <p role="alert">{error}</p>}
      <footer>
        <button type="button" className="button primary" onClick={genie.closePanel}>Done</button>
      </footer>
    </div>
  );
}
