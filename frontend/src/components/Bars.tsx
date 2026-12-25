"use client";
/** The bar at the top with the place and the food choice, each with its own button, and on phones the bar at the bottom with the cart and the order. */
import { allergenLabel, DIETS } from "@/lib/labels";
import type { Genie } from "@/lib/useGenie";
import { CountUp } from "./CountUp";
import { Icon } from "./Icons";
import { SHORT_STATUS } from "./OrderCard";
import { usePulse } from "./usePulse";
import styles from "./Bars.module.css";

export function Logo() {
  return (
    <span className={styles.logo}>
      <svg viewBox="0 0 40 32" width="38" height="30" aria-hidden="true">
        <path d="M5 24A15 15 0 0 1 35 24Z" fill="var(--brinjal)" />
        <circle cx="20" cy="6.5" r="3" fill="var(--marigold)" />
        <rect x="1" y="26" width="38" height="4.5" rx="2.25" fill="var(--brinjal)" />
      </svg>
      genie
    </span>
  );
}

const orderText = ({ order }: Genie) => order && SHORT_STATUS[order.status];

/** Always visible, with an account too. Nobody should wait at the door for a simulated dinner, or wonder what they paid. */
export function DemoNote({ onSignUp }: { onSignUp?: () => void }) {
  return (
    <aside className={styles.note} aria-label="About this shop">
      Demo shop: no real food, no payment.
      {onSignUp && <button onClick={onSignUp}>Create account</button>}
    </aside>
  );
}

export function TopBar({ genie, onOrder }: { genie: Genie; onOrder: () => void }) {
  const { user } = genie;
  const never = user.allergens.map(allergenLabel);
  const status = orderText(genie);
  return (
    <header className={styles.top}>
      <h1>
        <Logo />
      </h1>
      <div className={styles.choices}>
        <button className={styles.choice} onClick={() => genie.show("place")}>
          <Icon name="pin" size={18} />
          <span className="sr-only">Deliver to </span>
          <strong>{user.city}</strong>
          <span className={styles.address}>{user.address}</span>
          <Icon name="down" size={16} />
        </button>
        <button className={styles.choice} onClick={() => genie.show("food")}>
          <span className="sr-only">Food choice: </span>
          <strong>{DIETS.find(({ value }) => value === user.diet)!.label}</strong>
          {never.length > 0 && (
            <span className={styles.never}>
              <Icon name="stop" size={14} />
              <span className="sr-only">never {never.join(", ")}</span>
              <span className={styles.names} aria-hidden="true">{never.join(", ")}</span>
              <span className={styles.count} aria-hidden="true">{never.length}</span> {/* on a phone there is no room for the names */}
            </span>
          )}
          <Icon name="down" size={16} />
        </button>
      </div>
      {status && (
        <button className={styles.order} onClick={onOrder}>
          <Icon name="scooter" size={20} /> {status}
        </button>
      )}
      <button className={styles.profile} onClick={() => genie.show("profile")} aria-label="Your profile">
        <Icon name="person" />
      </button>
    </header>
  );
}

export function BottomBar({ genie, onOrder }: { genie: Genie; onOrder: () => void }) {
  const count = genie.cart.items.reduce((sum, line) => sum + line.quantity, 0);
  const cart = usePulse<HTMLButtonElement>(genie.cartPulse, 1.05);
  const status = orderText(genie);
  return (
    <nav className={styles.bottom} aria-label="Cart and order">
      <button className={count ? styles.cartFull : styles.cartEmpty} onClick={() => genie.show("cart")} data-cart-target ref={cart}>
        <Icon name="bag" />
        {count ? `${count} ${count === 1 ? "item" : "items"}` : "Cart is empty"}
        {count > 0 && (
          <strong>
            <CountUp from={0} value={genie.cart.total} />
          </strong>
        )}
      </button>
      {status && (
        <button className={styles.track} onClick={onOrder}>
          <Icon name="scooter" size={20} /> {status}
        </button>
      )}
    </nav>
  );
}
