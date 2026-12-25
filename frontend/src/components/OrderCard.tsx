"use client";
/** Where the food is: five steps, the current one, and the minutes left. */
import { motion } from "motion/react";
import { rupees } from "@/lib/labels";
import { ORDER_STEPS, type Order, type OrderStep } from "@/lib/types";
import type { Genie } from "@/lib/useGenie";
import { Icon } from "./Icons";
import styles from "./OrderCard.module.css";

const STEPS: Record<OrderStep, { label: string; headline: string; icon: Parameters<typeof Icon>[0]["name"] }> = {
  PLACED: { label: "Placed", headline: "Order's in", icon: "note" },
  ACCEPTED: { label: "Accepted", headline: "The kitchen said yes", icon: "tick" },
  PREPARING: { label: "Preparing", headline: "It's on the stove", icon: "pan" },
  OUT_FOR_DELIVERY: { label: "Out for delivery", headline: "On its way to you", icon: "scooter" },
  DELIVERED: { label: "Delivered", headline: "It's here. Eat while it's hot!", icon: "home" },
};

export const SHORT_STATUS: Record<Order["status"], string> = {
  PLACED: "Placed",
  ACCEPTED: "Accepted",
  PREPARING: "Preparing",
  OUT_FOR_DELIVERY: "On the way",
  DELIVERED: "Delivered",
  CANCELLED: "Order cancelled",
};

export function OrderCard({ order, genie }: { order: Order; genie: Genie }) {
  const cancelled = order.status === "CANCELLED";
  const step = ORDER_STEPS.indexOf(order.status as OrderStep); // -1 when cancelled: then no steps are drawn
  const lastStep = ORDER_STEPS.length - 1;

  return (
    <section className={styles.card} data-order aria-label="Your order">
      <header>
        <div aria-live="polite">
          <h3>{cancelled ? "Order cancelled" : STEPS[ORDER_STEPS[step]].headline}</h3>
          <p>
            {order.restaurant_name} · Order {order.id}
          </p>
          <p>{order.items.map((item) => `${item.quantity} × ${item.name}`).join(", ")}</p>
          <p>
            <strong className="numbers">{rupees(order.total)}</strong> · To {[order.delivery_address, order.delivery_city].filter(Boolean).join(", ")}
          </p>
        </div>
        {!cancelled && step < lastStep && (
          <p className={styles.eta}>
            <strong className="numbers">{order.minutes_left}</strong> min
          </p>
        )}
      </header>

      {!cancelled && (
        <div className={styles.timeline}>
          <div className={styles.line}>
            <motion.div
              className={styles.fill}
              initial={{ scaleX: 0 }}
              animate={{ scaleX: step / lastStep }}
              transition={{ duration: 0.9, ease: "easeInOut" }}
            />
          </div>
          <ol>
            {ORDER_STEPS.map((status, i) => {
              const state = i < step ? "past" : i === step ? "now" : "next";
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

      {order.can_cancel && (
        <button className={styles.cancel} onClick={() => genie.cancelOrder(order.id)} disabled={genie.busy}>
          Cancel order
        </button>
      )}
      {["PREPARING", "OUT_FOR_DELIVERY"].includes(order.status) && (
        <p className={styles.tooLate}>The kitchen has started, so this can't be cancelled any more.</p>
      )}
    </section>
  );
}
