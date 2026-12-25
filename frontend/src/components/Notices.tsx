"use client";
/** Messages with a next step: a dish the server refuses, a cart from another kitchen, and trouble. */
import { motion } from "motion/react";
import { plainReason, splitName } from "@/lib/labels";
import type { ChatItem, MenuDish } from "@/lib/types";
import type { Genie } from "@/lib/useGenie";
import { DishArt } from "./Art";
import { Icon } from "./Icons";
import { Marks } from "./Marks";
import styles from "./Notices.module.css";

export function Refusal({ dish }: { dish: MenuDish }) {
  const { name } = splitName(dish.name);
  return (
    <div className={styles.refusal}>
      <motion.div
        className={styles.refused}
        animate={{ x: [0, -7, 6, -4, 2, 0] }} // shakes its head once
        transition={{ duration: 0.38, delay: 0.25 }}
      >
        <span className={styles.art}>
          <DishArt name={name} cuisine="" />
          <span className={styles.cross}>
            <Icon name="close" size={30} />
          </span>
        </span>
        <div>
          <h3>I'm keeping {name} out of your cart</h3>
          <p>{dish.reason && plainReason(dish.reason)}</p>
          <Marks dish={dish} />
        </div>
      </motion.div>
    </div>
  );
}

/** Below Genie's words. Genie cannot loosen the food rules, so this opens the panel where the user can. */
export function FoodButton({ genie }: { genie: Genie }) {
  return <button className="button quiet" onClick={() => genie.show("food")}>Change my food choice or allergies</button>;
}

export function SwitchKitchen({ item, genie }: { item: ChatItem & { kind: "switch" }; genie: Genie }) {
  const current = genie.cart.restaurant;
  if (!current) return null; // the cart is empty by now, so there is nothing to decide
  return (
    <div className={styles.notice}>
      <h3>One kitchen at a time</h3>
      <p>
        Your cart is from {current.name}. {item.dish.name} is from {item.place.name}.
      </p>
      <div className={styles.buttons}>
        <button className="button primary" onClick={() => genie.switchKitchen(item)} disabled={genie.changing}>
          Start a new cart
        </button>
        <button className="button quiet" onClick={() => genie.dismiss(item.id)}>
          Keep my cart
        </button>
      </div>
    </div>
  );
}

/** "Order again" with something in the cart. Nothing goes out of it before the user decides. */
export function ReplaceCart({ item, genie }: { item: ChatItem & { kind: "replace" }; genie: Genie }) {
  if (genie.cart.items.length === 0) return null; // nothing is lost any more, so there is nothing to decide
  return (
    <div className={styles.buttons}>
      <button className="button primary" onClick={() => genie.answerReplace(item, true)} disabled={genie.busy}>
        Replace my cart
      </button>
      <button className="button quiet" onClick={() => genie.answerReplace(item, false)} disabled={genie.busy}>
        Keep my cart
      </button>
    </div>
  );
}

export function Problem({ item, genie }: { item: ChatItem & { kind: "error" }; genie: Genie }) {
  const { message, retryText, confidence } = item;
  return (
    <div className={styles.notice} role="alert">
      <h3>That didn't work</h3>
      <p>{message}</p>
      {retryText && (
        <div className={styles.buttons}>
          <button
            className="button primary" disabled={genie.busy}
            onClick={() => {
              genie.dismiss(item.id);
              genie.send(retryText, confidence); // a spoken "yes" that was hard to hear stays one
            }}
          >
            Try again
          </button>
        </div>
      )}
    </div>
  );
}
