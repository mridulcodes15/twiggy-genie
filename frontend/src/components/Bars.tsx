"use client";
/** The bar at the top, and on phones the bar at the bottom with the cart and the order. */
import { cartCount, cartTotal } from "@/lib/cartMath";
import { ORDER_STEPS } from "@/lib/types";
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

function orderText({ order }: Genie) {
  if (!order) return null;
  return order.cancelled ? "Order cancelled" : SHORT_STATUS[ORDER_STEPS[order.step]];
}

/** Always visible in the demo. Nobody should wait at the door for a simulated dinner. */
export function DemoNote({ onSignUp }: { onSignUp: () => void }) {
  return (
    <aside className={styles.note} aria-label="About this demo">
      Demo: orders are simulated, nothing real is delivered.
      <button onClick={onSignUp}>Create a real account</button>
    </aside>
  );
}

export function TopBar({ genie, onProfile, onOrder }: { genie: Genie; onProfile: () => void; onOrder: () => void }) {
  const status = orderText(genie);
  return (
    <header className={styles.top}>
      <h1>
        <Logo />
      </h1>
      <button className={styles.place} onClick={onProfile}>
        <span className="sr-only">Change where to deliver: </span>
        <Icon name="pin" size={18} />
        <span className={styles.city}>{genie.profile.city}</span>
        <span className={styles.address}>{genie.profile.address}</span>
      </button>
      {status && (
        <button className={styles.order} onClick={onOrder}>
          <Icon name="scooter" size={20} /> {status}
        </button>
      )}
      <button className={styles.profile} onClick={onProfile} aria-label="Your profile">
        <Icon name="person" />
      </button>
    </header>
  );
}

export function BottomBar({ genie, onCart, onOrder }: { genie: Genie; onCart: () => void; onOrder: () => void }) {
  const count = cartCount(genie.cart);
  const cart = usePulse<HTMLButtonElement>(genie.cartPulse, 1.05);
  const status = orderText(genie);
  return (
    <nav className={styles.bottom} aria-label="Cart and order">
      <button className={count ? styles.cartFull : styles.cartEmpty} onClick={onCart} data-cart-target ref={cart}>
        <Icon name="bag" />
        {count ? `${count} ${count === 1 ? "dish" : "dishes"}` : "Cart is empty"}
        {count > 0 && (
          <strong>
            <CountUp from={0} value={cartTotal(genie.cart)} />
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
