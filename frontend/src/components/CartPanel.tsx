"use client";
/** The cart as a restaurant bill. On a desktop it is always there, on a phone it opens as a sheet. */
import { AnimatePresence, motion } from "motion/react";
import { cartEta, cartTotal, rupees } from "@/lib/cartMath";
import { findDish, findRestaurant } from "@/lib/mockData";
import { whyNot } from "@/lib/safety";
import type { CartLine } from "@/lib/types";
import type { Genie } from "@/lib/useGenie";
import { DishArt } from "./Art";
import { CountUp } from "./CountUp";
import { Icon } from "./Icons";
import { Marks } from "./Marks";
import { usePulse } from "./usePulse";
import styles from "./CartPanel.module.css";

export function CartPanel({ genie, onLeave }: { genie: Genie; onLeave?: () => void }) {
  const { cart, busy } = genie;
  const bill = usePulse<HTMLElement>(genie.cartPulse, 1.03);
  const place = cart[0] && findRestaurant(findDish(cart[0].dishId).restaurantId);

  function check() {
    onLeave?.(); // on a phone: close the sheet, the ticket is in the chat
    genie.checkOrder();
  }

  return (
    <section className={styles.bill} data-cart-target ref={bill}>
      <header>
        <h2>Your cart</h2>
        {place && <p>{place.name}</p>}
      </header>

      {!place ? (
        <div className={styles.empty}>
          <EmptyPlate />
          <h3>An empty plate</h3>
          <p>Tell me what you feel like, or tap Add on a dish.</p>
        </div>
      ) : (
        <>
          <ul className={styles.lines}>
            <AnimatePresence initial={false}>
              {cart.map((line) => (
                <motion.li
                  key={line.dishId}
                  layout="position"
                  exit={{ opacity: 0, x: 40 }}
                  transition={{ duration: 0.22 }}
                >
                  <Line line={line} genie={genie} />
                </motion.li>
              ))}
            </AnimatePresence>
          </ul>
          <footer>
            <p className={styles.eta}>
              <Icon name="clock" size={19} /> About {cartEta(cart)} min
            </p>
            <p className={styles.total}>
              Total{" "}
              <strong>
                <CountUp from={0} value={cartTotal(cart)} />
              </strong>
            </p>
            <button className="button primary" onClick={check} disabled={busy}>
              Check my order
            </button>
          </footer>
        </>
      )}
    </section>
  );
}

function Line({ line, genie }: { line: CartLine; genie: Genie }) {
  const dish = findDish(line.dishId);
  const reason = whyNot(dish, genie.profile);
  const change = (by: number) => genie.setQuantity(line.dishId, line.quantity + by);
  return (
    <div className={styles.line}>
      <span className={styles.art}>
        <DishArt name={dish.name} cuisine={findRestaurant(dish.restaurantId).cuisine} />
      </span>
      <div className={styles.what}>
        <h3>{dish.name}</h3>
        <Marks dish={dish} profile={genie.profile} />
        {reason && <p className={styles.reason}>{reason}. Please take it out.</p>}
      </div>
      <button
        className={styles.remove}
        onClick={() => genie.removeDish(line.dishId)}
        disabled={genie.sending}
        aria-label={`Remove ${dish.name}`}
      >
        <Icon name="bin" size={20} />
      </button>
      <div className={styles.stepper} role="group" aria-label={`How many ${dish.name}`}>
        <button onClick={() => change(-1)} disabled={line.quantity === 1 || genie.sending} aria-label="One less">
          <Icon name="minus" size={20} />
        </button>
        <span className="numbers" aria-live="polite">{line.quantity}</span>
        <button onClick={() => change(1)} disabled={line.quantity === 50 || genie.sending} aria-label="One more">
          <Icon name="plus" size={20} />
        </button>
      </div>
      <strong className={`${styles.price} numbers`}>{rupees(dish.price * line.quantity)}</strong>
    </div>
  );
}

const EmptyPlate = () => (
  <svg viewBox="0 0 160 120" width="170" aria-hidden="true">
    <circle cx="80" cy="60" r="44" fill="var(--cream)" stroke="var(--sand)" strokeWidth="5" />
    <circle cx="80" cy="60" r="29" fill="none" stroke="var(--sand)" strokeWidth="3" strokeDasharray="5 7" strokeLinecap="round" />
    <path d="M20 26v18a7 7 0 0 0 14 0V26M27 26v70M138 96V26c-9 6-11 22-10 36h10" fill="none" stroke="var(--brinjal)" strokeWidth="5" strokeLinecap="round" strokeLinejoin="round" />
  </svg>
);
