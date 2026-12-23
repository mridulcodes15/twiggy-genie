"use client";
/**
 * A panel over the page: from the right on a desktop, from the bottom on a phone.
 * It is a real <dialog>, so the browser itself keeps the focus inside and closes it with Escape.
 */
import { motion } from "motion/react";
import { useEffect, useRef } from "react";
import { Icon } from "./Icons";
import styles from "./Sheet.module.css";

export function Sheet({ title, onClose, children }: { title: string; onClose: () => void; children: React.ReactNode }) {
  const dialog = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    dialog.current?.showModal();
  }, []);

  return (
    <motion.dialog
      ref={dialog}
      className={styles.sheet}
      aria-label={title}
      initial={{ opacity: 0, y: 60 }}
      animate={{ opacity: 1, y: 0 }}
      exit={{ opacity: 0, y: 60 }}
      transition={{ duration: 0.25, ease: "easeOut" }}
      onCancel={(event) => {
        event.preventDefault(); // let our own exit animation play
        onClose();
      }}
      onClick={(event) => event.target === dialog.current && onClose()} // a click outside the content
    >
      <div className={styles.inside}>
        <button className={styles.close} onClick={onClose} aria-label={`Close ${title}`}>
          <Icon name="close" />
        </button>
        {children}
      </div>
    </motion.dialog>
  );
}
