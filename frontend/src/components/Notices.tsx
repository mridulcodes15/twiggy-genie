"use client";
/** Messages with a next step: a dish we refuse, a cart from another kitchen, and a lost connection. */
import { motion } from "motion/react";
import { useRef } from "react";
import { findDish, findRestaurant } from "@/lib/mockData";
import type { ChatItem } from "@/lib/types";
import type { Genie } from "@/lib/useGenie";
import { DishArt } from "./Art";
import { DishCard } from "./Dishes";
import { Icon } from "./Icons";
import { Marks } from "./Marks";
import styles from "./Notices.module.css";

export function Refusal({ item, genie }: { item: ChatItem & { kind: "refusal" }; genie: Genie }) {
  const dish = findDish(item.dishId);
  return (
    <div className={styles.refusal}>
      <motion.div
        className={styles.refused}
        animate={{ x: [0, -7, 6, -4, 2, 0] }} // shakes its head once
        transition={{ duration: 0.38, delay: 0.25 }}
      >
        <span className={styles.art}>
          <DishArt name={dish.name} cuisine={findRestaurant(dish.restaurantId).cuisine} />
          <span className={styles.cross}>
            <Icon name="close" size={30} />
          </span>
        </span>
        <div>
          <h3>{item.reason}</h3>
          <p>I've kept {dish.name} out of your cart.</p>
          <Marks dish={dish} profile={genie.profile} />
        </div>
      </motion.div>
      {item.alternativeId ? (
        <motion.div
          initial={{ opacity: 0, y: 14 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.3, delay: 0.7 }} // the reason first, then the idea
        >
          <p className={styles.instead}>This one is safe for you, from the same kitchen:</p>
          <div className={styles.alternative}>
            <DishCard dishId={item.alternativeId} genie={genie} />
          </div>
        </motion.div>
      ) : (
        <p className={styles.instead}>Nothing else at this kitchen fits your food rules. Try another place?</p>
      )}
    </div>
  );
}

export function SwitchKitchen({ item, genie }: { item: ChatItem & { kind: "switch" }; genie: Genie }) {
  const box = useRef<HTMLDivElement>(null);
  const next = findDish(item.dishId);
  const current = genie.cart[0] && findRestaurant(findDish(genie.cart[0].dishId).restaurantId);
  if (!current) return null; // the cart is empty by now, so there is nothing to decide
  return (
    <div className={styles.notice} ref={box}>
      <h3>One kitchen at a time</h3>
      <p>
        Your cart is from {current.name}. {next.name} is from {findRestaurant(next.restaurantId).name}.
      </p>
      <div className={styles.buttons}>
        <button className="button primary" onClick={() => genie.switchKitchen(item, box.current)}>
          Start a new cart
        </button>
        <button className="button quiet" onClick={() => genie.dismiss(item.id)}>
          Keep my cart
        </button>
      </div>
    </div>
  );
}

export function Problem({ onRetry }: { onRetry: () => void }) {
  return (
    <div className={styles.notice} role="alert">
      <h3>I couldn't reach the kitchens</h3>
      <p>Your cart is safe. Check your internet, then try again.</p>
      <div className={styles.buttons}>
        <button className="button primary" onClick={onRetry}>
          Try again
        </button>
      </div>
    </div>
  );
}
