"use client";
/** What Genie did, in plain words. The raw tool call is one tap away under "Details". */
import { AnimatePresence, motion } from "motion/react";
import { useState } from "react";
import type { Step } from "@/lib/types";
import { Icon } from "./Icons";
import styles from "./Activity.module.css";

export function Activity({ steps }: { steps: Step[] }) {
  const [open, setOpen] = useState(true);
  const working = steps.some((step) => step.status === "running");
  if (steps.length === 0) return null;

  return (
    <div className={styles.activity} role="group" aria-label="What Genie did">
      <button className={styles.toggle} onClick={() => setOpen(!open)} aria-expanded={open}>
        {working ? "On it" : "What I did"}
        <span className={open ? styles.up : undefined}>
          <Icon name="down" size={18} />
        </span>
      </button>
      {open && (
        <ol>
          {steps.map((step) => (
            <StepRow key={step.id} step={step} />
          ))}
        </ol>
      )}
    </div>
  );
}

function StepRow({ step }: { step: Step }) {
  const [details, setDetails] = useState(false);
  const running = step.status === "running";
  return (
    <motion.li
      id={step.id} // a dish flies into the cart from here
      className={styles.step}
      initial={{ opacity: 0, x: -12 }}
      animate={{ opacity: 1, x: 0 }}
      transition={{ duration: 0.25 }}
    >
      <span className={`${styles.dot} ${styles[step.status]}`}>
        {!running && (
          <motion.span initial={{ scale: 0.3 }} animate={{ scale: 1 }} transition={{ type: "spring", duration: 0.35 }}>
            <Icon name={step.status === "refused" ? "close" : "tick"} size={15} />
          </motion.span>
        )}
      </span>
      <span className={styles.text}>{running ? `${step.summary}…` : step.summary}</span>
      {!running && (
        <button className={styles.more} onClick={() => setDetails(!details)} aria-expanded={details}>
          Details<span className="sr-only"> about: {step.summary}</span>
        </button>
      )}
      <AnimatePresence>
        {details && (
          <motion.pre
            className={styles.raw}
            tabIndex={0}
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            transition={{ duration: 0.15 }}
          >
            <b>{step.tool}</b>
            {`\nsent  ${JSON.stringify(step.details?.input)}\ngot   ${JSON.stringify(step.details?.output, null, 1)}`}
          </motion.pre>
        )}
      </AnimatePresence>
    </motion.li>
  );
}
