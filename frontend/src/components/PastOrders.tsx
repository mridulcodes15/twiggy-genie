"use client";
/** Old orders, each with "Order again". As a list in a panel, and in the chat when Genie asks which one is meant. */
import { dayAndTime, rupees } from "@/lib/labels";
import type { Order } from "@/lib/types";
import type { Genie } from "@/lib/useGenie";
import { SHORT_STATUS } from "./OrderCard";
import panel from "./Panels.module.css";
import styles from "./PastOrders.module.css";

export function OrdersPanel({ genie }: { genie: Genie }) {
  return (
    <div className={panel.panel}>
      <h2>Your orders</h2>
      {genie.orders.length === 0
        ? <p className={styles.none}>No orders yet. Everything you order will be here, one tap away from coming again.</p>
        : <PastOrders orders={genie.orders} genie={genie} />}
    </div>
  );
}

export function PastOrders({ orders, genie }: { orders: Order[]; genie: Genie }) {
  return (
    <ul className={styles.list}>
      {orders.map((order) => (
        <li key={order.id} className={styles.order}>
          <p className={styles.date}>
            <span>{dayAndTime(order.placed_at)}</span> <span className={styles.status}>{SHORT_STATUS[order.status]}</span>
          </p>
          <h3>{order.restaurant_name}</h3>
          <p>{order.items.map((item) => `${item.quantity} × ${item.name}`).join(", ")}</p>
          <div className={styles.foot}>
            <strong className="numbers">{rupees(order.total)}</strong>
            <button
              className="button quiet" onClick={() => genie.orderAgain(order.id)} disabled={genie.busy}
              aria-label={`Order again: ${order.restaurant_name}, ${dayAndTime(order.placed_at)}`}
            >
              Order again
            </button>
          </div>
        </li>
      ))}
    </ul>
  );
}
