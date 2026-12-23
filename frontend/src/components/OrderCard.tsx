"use client";
/** Where the food is: five steps, the current one, and the minutes left. */
import { motion } from "motion/react";
import { cartEta } from "@/lib/cartMath";
import { findDish, findRestaurant } from "@/lib/mockData";
import { ORDER_STEPS } from "@/lib/types";
import type { Genie } from "@/lib/useGenie";
import { Icon } from "./Icons";
import styles from "./OrderCard.module.css";

type Status = (typeof ORDER_STEPS)[number];

const STEPS: Record<Status, { label: string; headline: string; icon: Parameters<typeof Icon>[0]["name"] }> = {
  PLACED: { label: "Placed", headline: "Order's in", icon: "note" },
  ACCEPTED: { label: "Accepted", headline: "The kitchen said yes", icon: "tick" },
  PREPARING: { label: "Preparing", headline: "It's on the stove", icon: "pan" },
  OUT_FOR_DELIVERY: { label: "Out for delivery", headline: "On its way to you", icon: "scooter" },
  DELIVERED: { label: "Delivered", headline: "It's here. Eat while it's hot!", icon: "home" },
};

export const SHORT_STATUS: Record<Status, string> = {
  PLACED: "Placed",
  ACCEPTED: "Accepted",
  PREPARING: "Preparing",
  OUT_FOR_DELIVERY: "On the way",
  DELIVERED: "Delivered",
};

export function OrderCard({ genie }: { genie: Genie }) {
  const { order } = genie;
  if (!order) return null;
  const current = STEPS[ORDER_STEPS[order.step]];
  const place = findRestaurant(findDish(order.lines[0].dishId).restaurantId);
  const lastStep = ORDER_STEPS.length - 1;

  // The same moments as app/simulator.py: accepted after 1 minute, cooking after 2, then the ride.
  const passed = [0, 1, 2, cartEta(order.lines) - place.travelMinutes, order.etaMinutes][order.step];

  return (
    <section className={styles.card} data-order aria-label="Your order">
      <header>
        <div aria-live="polite">
          <h3>{order.cancelled ? "Order cancelled" : current.headline}</h3>
          <p>
            {place.name} · Order {order.id}
          </p>
        </div>
        {!order.cancelled && order.step < lastStep && (
          <p className={styles.eta}>
            <strong className="numbers">{order.etaMinutes - passed}</strong> min
          </p>
        )}
      </header>

      {!order.cancelled && (
        <div className={styles.timeline}>
          <div className={styles.line}>
            <motion.div
              className={styles.fill}
              initial={{ scaleX: 0 }}
              animate={{ scaleX: order.step / lastStep }}
              transition={{ duration: 0.9, ease: "easeInOut" }}
            />
          </div>
          <ol>
            {ORDER_STEPS.map((status, i) => {
              const state = i < order.step ? "past" : i === order.step ? "now" : "next";
              return (
                <li key={status} className={styles[state]} aria-current={state === "now" ? "step" : undefined}>
                  <span className={styles.icon}>
                    <Icon name={STEPS[status].icon} />
                  </span>
                  {STEPS[status].label}
                </li>
              );
            })}
          </ol>
        </div>
      )}

      {!order.cancelled && order.step <= 1 && (
        <button className={styles.cancel} onClick={genie.cancelOrder} disabled={genie.busy}>
          Cancel order
        </button>
      )}
    </section>
  );
}
