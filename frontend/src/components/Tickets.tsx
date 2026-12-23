"use client";
/**
 * The order as a paper ticket. Nothing is ordered until the user says yes on one of these,
 * by pressing the button or by typing "yes".
 */
import { AnimatePresence, motion } from "motion/react";
import { cartEta, cartTotal, HIGH_VALUE, rupees } from "@/lib/cartMath";
import { findDish, findRestaurant } from "@/lib/mockData";
import { whyNot } from "@/lib/safety";
import type { ChatItem } from "@/lib/types";
import type { Genie } from "@/lib/useGenie";
import { CountUp } from "./CountUp";
import { Icon } from "./Icons";
import { DietMark } from "./Marks";
import styles from "./Tickets.module.css";

const enter = {
  initial: { scale: 0.94, y: 16 },
  animate: { scale: 1, y: 0 },
  transition: { type: "spring", duration: 0.4, bounce: 0.3 },
} as const;

export function PreviewTicket({ item, genie }: { item: ChatItem & { kind: "preview" }; genie: Genie }) {
  const lines = item.placedLines ?? genie.cart; // an open ticket always shows the cart as it is now
  const { profile, busy } = genie;

  if (item.status === "old") return <p className={styles.old}>An earlier version of your order</p>;
  if (lines.length === 0) return <p className={styles.old}>Your cart is empty now. Pick something new?</p>;

  const total = cartTotal(lines);
  const place = findRestaurant(findDish(lines[0].dishId).restaurantId);
  const problem = lines.find((line) => whyNot(findDish(line.dishId), profile));

  return (
    <motion.section className={styles.ticket} aria-label="Check your order" {...enter}>
      <header>
        <h3>{place.name}</h3>
        <p>
          <Icon name="home" size={18} /> {profile.address || profile.city}
        </p>
      </header>

      <ul className={styles.lines}>
        {lines.map((line) => {
          const dish = findDish(line.dishId);
          return (
            <li key={line.dishId}>
              <b className="numbers">{line.quantity} ×</b>
              <span>
                {dish.name} <DietMark type={dish.vegType} withLabel={false} />
              </span>
              <span className="numbers">{rupees(dish.price * line.quantity)}</span>
            </li>
          );
        })}
      </ul>

      <div className={styles.tear} aria-hidden="true" />

      <dl className={styles.sums}>
        <div>
          <dt>Total</dt>
          <dd>
            <CountUp value={total} />
          </dd>
        </div>
        <div>
          <dt>At your door in</dt>
          <dd>{cartEta(lines)} min</dd>
        </div>
      </dl>

      {item.status !== "placed" && (
        <>
          {problem ? (
            <p className={styles.problem}>
              {findDish(problem.dishId).name}: {whyNot(findDish(problem.dishId), profile)?.toLowerCase()}. Take it out to
              go on.
            </p>
          ) : (
            total > profile.budget && (
              <p className={styles.warning}>
                That's {rupees(total - profile.budget)} over your usual {rupees(profile.budget)}.
              </p>
            )
          )}
          {item.status === "open" && (
            <>
              <div className={styles.buttons}>
                <button className="button primary" onClick={genie.confirm} disabled={busy || !!problem}>
                  Yes, place order
                </button>
                <button className="button quiet" onClick={genie.askChange} disabled={busy}>
                  Change something
                </button>
              </div>
              <p className={styles.hint}>Or just type “yes”.</p>
            </>
          )}
        </>
      )}
      <Stamp show={item.status === "placed"} />
    </motion.section>
  );
}

export function BigOrderTicket({ item, genie }: { item: ChatItem & { kind: "bigOrder" }; genie: Genie }) {
  if (item.status === "old") return <p className={styles.old}>You changed the order, so this question is gone.</p>;
  const total = cartTotal(item.placedLines ?? genie.cart);
  return (
    <motion.section className={styles.big} aria-label="Confirm a big order" {...enter}>
      <h3>{item.status === "placed" ? "Big order" : "That's a big one. Sure?"}</h3>
      <p className={styles.bigTotal}>{rupees(total)}</p>
      <p>
        {item.status === "placed"
          ? "Thanks for checking twice."
          : `Nothing is ordered yet. Above ${rupees(HIGH_VALUE)}, I always ask twice.`}
      </p>
      {item.status === "open" && (
        <div className={styles.buttons}>
          <button className="button primary" onClick={genie.confirm} disabled={genie.busy}>
            Yes, order for {rupees(total)}
          </button>
          <button className="button quiet" onClick={genie.askChange} disabled={genie.busy}>
            Not yet
          </button>
        </div>
      )}
      <Stamp show={item.status === "placed"} />
    </motion.section>
  );
}

/** The rubber stamp that lands on the ticket once the order is in. */
function Stamp({ show }: { show: boolean }) {
  return (
    <AnimatePresence>
      {show && (
        <motion.p
          className={styles.stamp}
          initial={{ opacity: 0, scale: 2.2, rotate: -2 }}
          animate={{ opacity: 1, scale: 1, rotate: -9 }}
          transition={{ duration: 0.28, ease: [0.3, 0, 0.2, 1] }}
        >
          Ordered
        </motion.p>
      )}
    </AnimatePresence>
  );
}
