"use client";
/** The rest of the profile. Food and place have their own buttons at the top of the page. */
import { useState } from "react";
import { rupees } from "@/lib/labels";
import type { Genie } from "@/lib/useGenie";
import styles from "./Panels.module.css";

export function ProfilePanel({ genie, onSignOut }: { genie: Genie; onSignOut: () => void }) {
  const { user } = genie;
  const [budget, setBudget] = useState(user.budget);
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
      <div className={styles.budget}>
        <label htmlFor="budget">Usual budget per order</label>
        <output htmlFor="budget" className="numbers">{rupees(budget)}</output>
        <input
          id="budget" type="range" min={100} max={2000} step={50} value={budget}
          onChange={(event) => setBudget(Number(event.target.value))}
          style={{ "--filled": `${((budget - 100) / 1900) * 100}%` } as React.CSSProperties}
        />
        <p>I'll tell you when an order goes over. It won't stop you.</p>
      </div>
      {error && <p role="alert">{error}</p>}
      <footer>
        <button className="button primary" disabled={budget === user.budget}>Save</button>
        <button type="button" className="button quiet" onClick={onSignOut}>{user.is_demo ? "Leave the demo" : "Sign out"}</button>
      </footer>
    </form>
  );
}
