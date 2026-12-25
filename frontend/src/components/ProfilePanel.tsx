"use client";
/** The rest of the profile. Food and place have their own buttons at the top of the page. */
import { useState } from "react";
import { rupees } from "@/lib/labels";
import type { Genie } from "@/lib/useGenie";
import { Icon } from "./Icons";
import styles from "./Panels.module.css";

const SUGGESTED = 500;

export function ProfilePanel({ genie, onSignOut }: { genie: Genie; onSignOut: () => void }) {
  const { user } = genie;
  const [budget, setBudget] = useState(user.budget || SUGGESTED);
  const [touched, setTouched] = useState(user.budget > 0); // before that there is no budget, and the slider only waits in the middle
  const [error, setError] = useState<string | null>(null);

  async function save(event: React.FormEvent) {
    event.preventDefault();
    const problem = await genie.changeProfile({ budget });
    setError(problem);
    if (!problem) genie.closePanel();
  }

  return (
    <form className={styles.panel} onSubmit={save}>
      <h2>Your profile</h2>
      <p className={styles.email}>{user.email ?? "You're trying the demo. It lasts one day."}</p>
      <button type="button" className={`button quiet ${styles.orders}`} onClick={() => genie.show("orders")}>
        <Icon name="note" /> Your orders
      </button>
      <div className={styles.budget}>
        <label htmlFor="budget">Usual budget per order</label>
        <output htmlFor="budget" className="numbers">{touched ? rupees(budget) : "Not set"}</output>
        <input
          id="budget" type="range" min={100} max={2000} step={50} value={budget}
          onChange={(event) => {
            setBudget(Number(event.target.value));
            setTouched(true);
          }}
          style={{ "--filled": `${((budget - 100) / 1900) * 100}%` } as React.CSSProperties}
        />
        <p>{touched ? "I'll tell you when an order goes over. It won't stop you." : "Set one, and I'll tell you when an order goes over."}</p>
      </div>
      {error && <p role="alert">{error}</p>}
      <footer>
        <button className="button primary" disabled={!touched || budget === user.budget}>Save</button>
        <button type="button" className="button quiet" onClick={onSignOut}>{user.is_demo ? "Leave the demo" : "Sign out"}</button>
      </footer>
    </form>
  );
}
