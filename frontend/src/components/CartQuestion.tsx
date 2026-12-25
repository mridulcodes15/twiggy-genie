"use client";
/** After a change, the cart may not fit any more. It asks what to do, and takes nothing out by itself. */
import { cartTrouble, DIETS, plainReason } from "@/lib/labels";
import type { Genie } from "@/lib/useGenie";
import styles from "./Panels.module.css";

export function CartQuestion({ genie }: { genie: Genie }) {
  const { cart, user, before, changing } = genie;
  const { unfit, general, nothingFits } = cartTrouble(cart);
  const goBack = !before ? null
    : before.city !== user.city ? before.city
    : before.diet !== user.diet ? DIETS.find(({ value }) => value === before.diet)!.label
    : null; // no quick way back from a new allergy

  return (
    <div className={styles.panel}>
      <h2>Your cart doesn't fit any more</h2>
      <ul className={styles.reasons}>
        {general.map((text) => <li key={text}>{text}</li>)}
        {unfit.map((line) => (
          <li key={line.dish_id}>
            <strong>{line.name}</strong> {plainReason(line.problem!)}
          </li>
        ))}
      </ul>
      <p>Nothing is taken out yet, and it can't be ordered like this. What shall we do?</p>
      <div className={styles.choices}>
        <button type="button" className="button primary" onClick={genie.removeUnfit} disabled={changing}>
          {nothingFits ? "Empty my cart" : `Take out ${unfit.length === 1 ? unfit[0].name : `these ${unfit.length} dishes`}`}
        </button>
        {goBack && (
          <button type="button" className="button quiet" onClick={genie.goBack} disabled={changing}>
            Go back to {goBack}
          </button>
        )}
        <button type="button" className="button quiet" onClick={genie.closePanel}>Decide later</button>
      </div>
    </div>
  );
}
