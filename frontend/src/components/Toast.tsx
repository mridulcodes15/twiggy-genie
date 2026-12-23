"use client";
/** A short message at the bottom with an Undo button. It leaves by itself after six seconds. */
import { AnimatePresence, motion } from "motion/react";
import type { Toast as ToastData } from "@/lib/useGenie";
import styles from "./Toast.module.css";

export function Toast({ toast, onClose }: { toast: ToastData | null; onClose: () => void }) {
  return (
    <div className={styles.place} role="status">
      <AnimatePresence>
        {toast && (
          <motion.div
            key={toast.id}
            className={styles.toast}
            initial={{ opacity: 0, y: 24 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: 24 }}
            transition={{ duration: 0.2 }}
          >
            {toast.text}
            <button
              onClick={() => {
                toast.undo();
                onClose();
              }}
            >
              Undo
            </button>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
}
