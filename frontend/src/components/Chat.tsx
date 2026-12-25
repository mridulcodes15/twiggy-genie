"use client";
/** The conversation. Each kind of item has its own component; this file picks the right one. */
import { motion } from "motion/react";
import { useEffect, useRef, useState } from "react";
import type { ChatItem } from "@/lib/types";
import type { Genie } from "@/lib/useGenie";
import { Activity } from "./Activity";
import { DishGrid, DishSkeletons } from "./Dishes";
import { OrderCard } from "./OrderCard";
import { FoodButton, Problem, Refusal, ReplaceCart, SwitchKitchen } from "./Notices";
import { PastOrders } from "./PastOrders";
import { Places } from "./Places";
import { StreamedText } from "./StreamedText";
import { BigOrderTicket, PreviewTicket } from "./Tickets";
import { Welcome } from "./Welcome";
import styles from "./Chat.module.css";

/** Pixels kept free above the newest item, so the line before it stays readable. */
const ROOM_ABOVE = 120;

export function Chat({ genie }: { genie: Genie }) {
  const scroller = useRef<HTMLDivElement>(null);
  const following = useRef(true); // false once the user scrolls up to read something
  const { items } = genie;

  // Keep the newest item in view. It never scrolls past its beginning, so a long menu starts at the top.
  useEffect(() => {
    const last = items.at(-1);
    if (!last) return;
    // Your own message, and cards that need an answer, always come into view.
    if (["user", "preview", "refusal", "switch", "order", "places", "past", "replace"].includes(last.kind)) following.current = true;
    const row = scroller.current?.querySelector<HTMLElement>("[data-row]:last-child");
    if (following.current && row) scroller.current!.scrollTo({ top: row.offsetTop - ROOM_ABOVE });
  }, [items]);

  // Between two events nothing moves on the screen. This shows that Genie is still there.
  const last = items.at(-1);
  const thinking = genie.busy && (last?.kind === "user" || (last?.kind === "activity" && last.steps.every((s) => s.status !== "running")));

  const stopFollowing = () => {
    following.current = false;
  };

  return (
    <div className={styles.scroller} ref={scroller} onWheel={stopFollowing} onTouchMove={stopFollowing}>
      {items.length > 0 && <h2 className="sr-only">Your chat with Genie</h2>}
      {items.length === 0 ? (
        <Welcome genie={genie} />
      ) : (
        <ol className={styles.list}>
          {items.map((item) => (
            <motion.li
              key={item.id}
              data-row
              className={item.kind === "user" ? styles.mine : undefined}
              initial={{ opacity: 0, y: 18 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.28, ease: "easeOut" }}
            >
              <Item item={item} genie={genie} />
            </motion.li>
          ))}
          {thinking && <li><p className={styles.thinking} role="status">Genie is thinking</p></li>}
        </ol>
      )}
      <Announcer genie={genie} />
    </div>
  );
}

const ANNOUNCE_MS = 1000;

/**
 * Screen readers get each reply once, whole, instead of word by word. They read it when it appears here. Then it goes
 * away again: a hidden copy that stays would show up twice when you copy or search the page.
 * If Genie reads the reply aloud itself, the screen reader does not get it. Nobody understands two voices at once.
 */
function Announcer({ genie: { items, busy, voice } }: { genie: Genie }) {
  const reply = items.findLast((item) => item.kind === "reply");
  const [done, setDone] = useState<string | null>(null); // the reply that was read out already
  const id = reply?.id ?? null;

  useEffect(() => {
    if (busy || !id) return;
    const timer = setTimeout(() => setDone(id), ANNOUNCE_MS);
    return () => clearTimeout(timer);
  }, [busy, id]);

  return (
    <p className="sr-only" aria-live="polite">
      {reply?.kind === "reply" && !busy && voice.phase !== "speaking" && done !== id && reply.text}
    </p>
  );
}

function Item({ item, genie }: { item: ChatItem; genie: Genie }) {
  switch (item.kind) {
    case "user":
      return <p className={styles.slip}>{item.text}</p>;
    case "reply":
      return <StreamedText text={item.text} atOnce={item.restored} />;
    case "activity":
      return <Activity steps={item.steps} />;
    case "loading":
      return <DishSkeletons />;
    case "dishes":
      return <DishGrid dishes={item.dishes} place={item.place} genie={genie} />;
    case "refusal":
      return <Refusal dish={item.dish} />;
    case "food":
      return <FoodButton genie={genie} />;
    case "places":
      return <Places genie={genie} />;
    case "switch":
      return <SwitchKitchen item={item} genie={genie} />;
    case "preview":
      return item.preview.is_second_question
        ? <BigOrderTicket item={item} genie={genie} />
        : <PreviewTicket item={item} genie={genie} />;
    case "order":
      return <OrderCard order={item.order} genie={genie} />;
    case "past":
      return <PastOrders orders={item.orders} genie={genie} />;
    case "replace":
      return <ReplaceCart item={item} genie={genie} />;
    case "error":
      return <Problem item={item} genie={genie} />;
  }
}
