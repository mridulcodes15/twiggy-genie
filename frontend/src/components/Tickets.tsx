"use client";
/**
 * The order as a paper ticket, exactly as the server previewed it. Nothing is ordered until the user says yes,
 * by pressing the button, or by typing or saying "yes". All three send the same message.
 */
import { AnimatePresence, motion } from "motion/react";
import { rupees } from "@/lib/labels";
import type { ChatItem } from "@/lib/types";
import type { Genie } from "@/lib/useGenie";
import { Icon } from "./Icons";
import { DietMark, Minutes } from "./Marks";
import styles from "./Tickets.module.css";

const enter = {
  initial: { scale: 0.94, y: 16 },
  animate: { scale: 1, y: 0 },
  transition: { type: "spring", duration: 0.4, bounce: 0.3 },
} as const;

type Props = { item: ChatItem & { kind: "preview" }; genie: Genie };

/** The cart has the buttons for that. On a phone it opens, on a desktop it is there already, so the message box is next. */
function change(genie: Genie) {
  const cartIsThere = window.matchMedia("(min-width: 900px)").matches; // the same width as in page.module.css
  if (cartIsThere) document.getElementById("message")?.focus();
  else genie.show("cart");
}

export function PreviewTicket({ item, genie }: Props) {
  const { preview, status } = item;
  const { cart } = preview;
  if (status === "old") return <p className={styles.old}>Not ordered. This preview is closed.</p>;

  return (
    <motion.section className={styles.ticket} aria-label="Check your order" {...enter}>
      <header>
        <h3>{cart.restaurant!.name}</h3>
        <p>
          <Icon name="home" size={18} /> {preview.delivery_address ? `${preview.delivery_address}, ` : ""}{preview.delivery_city}
        </p>
        {!preview.delivery_address && status === "open" && (
          <button className={styles.address} onClick={() => genie.show("place")}>Add your address</button>
        )}
      </header>

      <ul className={styles.lines}>
        {cart.items.map((line) => (
          <li key={line.dish_id}>
            <b className="numbers">{line.quantity} ×</b>
            <span>
              {line.name} <DietMark type={line.veg_type} withLabel={false} />
              {line.option && <small>{line.option}</small>}
            </span>
            <span className="numbers">{rupees(line.line_total)}</span>
          </li>
        ))}
      </ul>

      <div className={styles.tear} aria-hidden="true" />

      <dl className={styles.sums}>
        <div>
          <dt>Total</dt>
          <dd className="numbers">{rupees(cart.total)}</dd>
        </div>
        <div>
          <dt>At your door in</dt>
          <dd><Minutes value={cart.eta_minutes} /></dd>
        </div>
      </dl>

      {(status === "open" || status === "waiting") && (
        <>
          {preview.budget_warning && <p className={styles.warning}>{preview.budget_warning}</p>}
          <Buttons genie={genie} yes="Yes, place order" no="Change something" />
          <p className={styles.hint}>Or just {genie.voice.canListen ? "say or type" : "type"} “yes”.</p>
        </>
      )}
      {(status === "changed" || status === "reloaded") && <Again genie={genie} status={status} />}
      <Stamp show={status === "placed"} />
    </motion.section>
  );
}

/** The second question of an expensive order. */
export function BigOrderTicket({ item, genie }: Props) {
  const { preview, status } = item;
  if (status === "old") return <p className={styles.old}>Not ordered. This question is closed.</p>;
  const total = rupees(preview.cart.total);
  return (
    <motion.section className={styles.big} aria-label="Confirm a big order" {...enter}>
      <h3>{status === "placed" ? "Big order" : "That's a big one. Sure?"}</h3>
      <p className={styles.bigTotal}>{total}</p>
      <p>{status === "placed" ? "Thanks for checking twice." : "Nothing is ordered yet. For big orders I always ask twice."}</p>
      {(status === "open" || status === "waiting") && <Buttons genie={genie} yes={`Yes, order for ${total}`} no="Not yet" />}
      {(status === "changed" || status === "reloaded") && <Again genie={genie} status={status} />}
      <Stamp show={status === "placed"} />
    </motion.section>
  );
}

function Buttons({ genie, yes, no }: { genie: Genie; yes: string; no: string }) {
  const resting = genie.busy || genie.changing;
  return (
    <div className={styles.buttons}>
      <button className="button primary" onClick={genie.confirm} disabled={resting}>
        {yes}
      </button>
      <button className="button quiet" onClick={() => change(genie)} disabled={resting}>
        {no}
      </button>
    </div>
  );
}

/** This ticket can't be ordered any more, but a new look is one tap away. */
function Again({ genie, status }: { genie: Genie; status: "changed" | "reloaded" }) {
  if (genie.cart.items.length === 0) return <p className={styles.warning}>Your cart is empty now.</p>;
  return (
    <>
      <p className={styles.warning}>
        {status === "changed" ? "Your cart or profile changed since then." : "Not ordered yet. The page was loaded again since then."}
      </p>
      <div className={styles.buttons}>
        <button className="button primary" onClick={genie.checkOrder} disabled={genie.busy || genie.changing}>
          Check again
        </button>
      </div>
    </>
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
