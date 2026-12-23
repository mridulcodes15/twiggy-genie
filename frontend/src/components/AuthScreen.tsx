"use client";
/**
 * Three ways in: the demo, logging in, or signing up in two short steps. All of them open the same app.
 * Any email and password work in the prototype.
 */
import { motion } from "motion/react";
import { useState } from "react";
import type { Session } from "@/lib/demo";
import type { Profile } from "@/lib/types";
import { DishArt } from "./Art";
import { Logo } from "./Bars";
import { DemoPicker } from "./DemoPicker";
import { ProfileFields } from "./ProfileFields";
import styles from "./AuthScreen.module.css";

const WALL = [
  // Nine different dishes on nine different patterns. "Breakfast" is only a pattern: idli is South Indian,
  // but the dosa already has that one. Phones show the first three.
  ["Masala Dosa", "South Indian"], ["Kadai Paneer", "North Indian"], ["Veg Thali", "Seafood"],
  ["Gulab Jamun", "Desserts"], ["Veg Dum Biryani", "Biryani"], ["Pani Puri", "Street Food"],
  ["Quinoa Salad", "Healthy"], ["Veg Hakka Noodles", "Chinese"], ["Idli Sambar", "Breakfast"],
];

const NEW_PROFILE: Profile = { diet: "veg", allergens: [], city: "Pune", address: "", budget: 500, location: null };

/** What the mock finds for everybody who logs in. */
const SAVED_PROFILE: Profile = {
  diet: "veg",
  allergens: ["peanut"],
  city: "Pune",
  address: "14 Prabhat Road, Erandwane",
  budget: 500,
  location: null,
};

export type FirstScreen = "login" | "signup";
type Props = { first: FirstScreen; onEnter: (session: Session) => void };

export function AuthScreen({ first, onEnter }: Props) {
  const [screen, setScreen] = useState<FirstScreen | "food" | "demo">(first);
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [profile, setProfile] = useState(NEW_PROFILE);
  const [error, setError] = useState<{ field: "email" | "password"; text: string } | null>(null);

  function submit(event: React.FormEvent) {
    event.preventDefault();
    if (screen === "food") return onEnter({ profile, demo: false });
    if (!/^\S+@\S+\.\S+$/.test(email)) return setError({ field: "email", text: "That email looks incomplete." });
    if (password.length < 8) return setError({ field: "password", text: "Use at least 8 characters." });
    setError(null);
    if (screen === "login") onEnter({ profile: SAVED_PROFILE, demo: false });
    else setScreen("food");
  }

  const go = (next: FirstScreen | "demo") => {
    setScreen(next);
    setError(null);
  };

  return (
    <div className={styles.page}>
      <div className={styles.wall} aria-hidden="true">
        {WALL.map(([name, cuisine], i) => (
          <motion.div
            key={name}
            initial={{ opacity: 0, scale: 0.9 }}
            animate={{ opacity: 1, scale: 1 }}
            transition={{ duration: 0.35, delay: i * 0.04 }}
          >
            <DishArt name={name} cuisine={cuisine} />
          </motion.div>
        ))}
      </div>

      <main className={styles.side}>
        <motion.form
          key={screen} // each screen slides in anew
          className={styles.form}
          onSubmit={submit}
          noValidate // our own messages are friendlier than the browser's
          initial={{ opacity: 0, y: 16 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.28 }}
        >
          <Logo />
          {screen === "demo" ? (
            <>
              <h1>Who's hungry?</h1>
              <DemoPicker onPick={(chosen) => onEnter({ profile: chosen, demo: true })} />
              <p className={styles.other}>
                <button type="button" onClick={() => go("login")}>
                  Back
                </button>
              </p>
            </>
          ) : screen === "food" ? (
            <>
              <h1>How do you eat?</h1>
              <ProfileFields profile={profile} onChange={setProfile} />
              <button className="button primary">Start eating</button>
            </>
          ) : (
            <>
              <h1>Dinner, sorted.</h1>
              <button type="button" className="button primary" onClick={() => go("demo")}>
                Try the demo
              </button>
              <p className={styles.or}>{screen === "login" ? "or sign in" : "or create an account"}</p>
              <Field
                label="Email" type="email" value={email} onChange={setEmail} autoComplete="email"
                error={error?.field === "email" ? error.text : undefined}
              />
              <Field
                label="Password" type="password" value={password} onChange={setPassword}
                autoComplete={screen === "login" ? "current-password" : "new-password"}
                error={error?.field === "password" ? error.text : undefined}
              />
              <button className="button quiet">{screen === "login" ? "Log in" : "Next"}</button>
              <p className={styles.other}>
                {screen === "login" ? "New here?" : "Been here before?"}{" "}
                <button type="button" onClick={() => go(screen === "login" ? "signup" : "login")}>
                  {screen === "login" ? "Sign up" : "Log in"}
                </button>
              </p>
            </>
          )}
        </motion.form>
      </main>
    </div>
  );
}

function Field({ label, error, onChange, ...input }: {
  label: string; type: string; value: string; autoComplete: string; error?: string; onChange: (value: string) => void;
}) {
  const id = label.toLowerCase();
  return (
    <div className={styles.field}>
      <label htmlFor={id}>{label}</label>
      <input
        id={id} {...input} onChange={(event) => onChange(event.target.value)}
        aria-invalid={!!error} aria-describedby={error ? `${id}-error` : undefined}
      />
      {error && <p id={`${id}-error`} role="alert">{error}</p>}
    </div>
  );
}
