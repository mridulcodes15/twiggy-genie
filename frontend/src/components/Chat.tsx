"use client";
/** The conversation. Each kind of item has its own component; this file picks the right one. */
import { motion } from "motion/react";
import { useEffect, useRef } from "react";
import type { ChatItem } from "@/lib/types";
import type { Genie } from "@/lib/useGenie";
import { Activity } from "./Activity";
import { DishGrid, DishSkeletons } from "./Dishes";
import { OrderCard } from "./OrderCard";
import { Problem, Refusal, SwitchKitchen } from "./Notices";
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
    if (["user", "preview", "bigOrder", "refusal", "switch", "order"].includes(last.kind)) following.current = true;
    const row = scroller.current?.querySelector<HTMLElement>("[data-row]:last-child");
    if (following.current && row) scroller.current!.scrollTo({ top: row.offsetTop - ROOM_ABOVE });
  }, [items]);

  // Screen readers get each reply once, whole, instead of word by word.
  const lastReply = items.findLast((item) => item.kind === "reply");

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
        </ol>
      )}
      <p className="sr-only" aria-live="polite">
        {lastReply?.kind === "reply" && lastReply.text}
      </p>
    </div>
  );
}

function Item({ item, genie }: { item: ChatItem; genie: Genie }) {
  switch (item.kind) {
    case "user":
      return <p className={styles.slip}>{item.text}</p>;
    case "reply":
      return <StreamedText text={item.text} />;
    case "activity":
      return <Activity steps={item.steps} />;
    case "loading":
      return <DishSkeletons />;
    case "dishes":
      return <DishGrid dishIds={item.dishIds} restaurantId={item.restaurantId} genie={genie} />;
    case "refusal":
      return <Refusal item={item} genie={genie} />;
    case "switch":
      return <SwitchKitchen item={item} genie={genie} />;
    case "preview":
      return <PreviewTicket item={item} genie={genie} />;
    case "bigOrder":
      return <BigOrderTicket item={item} genie={genie} />;
    case "order":
      return <OrderCard genie={genie} />;
    case "error":
      return <Problem onRetry={() => genie.send(item.retryText)} />;
  }
}
