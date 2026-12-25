"use client";
/**
 * Three ways in: the demo, logging in, or signing up. The demo and the sign-up ask the same two short questions, what do
 * you eat and where are you, and nothing is preselected. All three open the same app.
 */
import { motion } from "motion/react";
import { useState } from "react";
import { api } from "@/lib/api";
import { ApiError } from "@/lib/server";
import type { Diet, Location, User } from "@/lib/types";
import { DishArt } from "./Art";
import { Logo } from "./Bars";
import { FoodPicker } from "./FoodPicker";
import { PlacePicker } from "./PlacePicker";
import styles from "./AuthScreen.module.css";

const WALL = [
  // Nine different dishes on nine different patterns. "Breakfast" is only a pattern: idli is South Indian,
  // but the dosa already has that one. Phones show the first three.
  ["Masala Dosa", "South Indian"], ["Kadai Paneer", "North Indian"], ["Veg Thali", "Seafood"],
  ["Gulab Jamun", "Desserts"], ["Veg Dum Biryani", "Biryani"], ["Pani Puri", "Street Food"],
  ["Quinoa Salad", "Healthy"], ["Veg Hakka Noodles", "Chinese"], ["Idli Sambar", "Breakfast"],
];

export type FirstScreen = "login" | "signup";
type Props = { first: FirstScreen; onEnter: (user: User) => void };

export function AuthScreen({ first, onEnter }: Props) {
  const [screen, setScreen] = useState<FirstScreen | "food" | "place">(first);
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [demo, setDemo] = useState(false); // the two questions are for the demo, not for a new account
  const [diet, setDiet] = useState<Diet | null>(null);
  const [allergens, setAllergens] = useState<string[]>([]);
  const [error, setError] = useState<{ field?: "email" | "password"; text: string } | null>(null);
  const [entering, setEntering] = useState(false);

  /** Answers with what went wrong, or null. */
  async function enter(way: Promise<User>): Promise<string | null> {
    setEntering(true);
    setError(null);
    try {
      onEnter(await way);
      return null;
    } catch (problem) {
      if (!(problem instanceof ApiError)) throw problem;
      setEntering(false);
      if (problem.status !== 409) return problem.message;
      setScreen("signup"); // somebody took the email in the last minute, and that field is two screens back
      setError({ field: "email", text: problem.message });
      return null;
    }
  }

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    if (screen === "food") return diet ? go("place") : setError({ text: "Tap what you eat first." });
    if (!/^\S+@\S+\.\S+$/.test(email)) return setError({ field: "email", text: "That email looks incomplete." });
    if (password.length < 8) return setError({ field: "password", text: "Use at least 8 characters." });
    setError(null);
    if (screen === "login") {
      const problem = await enter(api.login(email, password));
      return problem ? setError({ text: problem }) : undefined;
    }
    setEntering(true);
    try {
      await api.checkEmail(email); // now, and not after two more questions
      setDemo(false);
      setScreen("food");
    } catch (problem) {
      if (!(problem instanceof ApiError)) throw problem;
      setError({ field: problem.status === 409 ? "email" : undefined, text: problem.message });
    } finally {
      setEntering(false);
    }
  }

  /** The second answer opens the app. The server checks both. */
  function finish(place: { city: string } | { location: Location }) {
    const answers = { diet: diet!, allergens, ...place };
    return enter(demo ? api.startDemo(answers) : api.signUp(email, password, answers));
  }

  const go = (next: FirstScreen | "food" | "place") => {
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
          {error && !error.field && <p className={styles.error} role="alert">{error.text}</p>}
          {screen === "food" ? (
            <>
              <h1><small>1 of 2</small> What do you eat?</h1>
              <FoodPicker
                diet={diet} allergens={allergens}
                onDiet={(diet) => {
                  setDiet(diet);
                  setError(null);
                }}
                onAllergen={(word, avoid) => setAllergens((all) => (avoid ? [...all, word] : all.filter((other) => other !== word)))}
              />
              <button className="button primary">Next</button>
              <p className={styles.other}>
                <button type="button" onClick={() => go(demo ? "login" : "signup")}>Back</button>
              </p>
            </>
          ) : screen === "place" ? (
            <>
              <h1><small>2 of 2</small> Where are you?</h1>
              <PlacePicker onCity={(city) => finish({ city })} onLocation={(location) => finish({ location })} />
              <p className={styles.other}>
                <button type="button" onClick={() => go("food")} disabled={entering}>Back</button>
              </p>
            </>
          ) : (
            <>
              <h1>Dinner, sorted.</h1>
              <button type="button" className="button primary" onClick={() => {
                setDemo(true);
                go("food");
              }}>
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
              <button className="button quiet" disabled={entering}>{screen === "login" ? "Log in" : "Next"}</button>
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
