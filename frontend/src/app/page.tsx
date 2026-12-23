"use client";
/** The whole app is one page: sign in first, then the chat with the cart next to it. */
import { AnimatePresence, MotionConfig } from "motion/react";
import { useState } from "react";
import { AuthScreen, type FirstScreen } from "@/components/AuthScreen";
import { CartPanel } from "@/components/CartPanel";
import { Chat } from "@/components/Chat";
import { Composer } from "@/components/Composer";
import { Flights } from "@/components/Flights";
import { ProfilePanel } from "@/components/ProfilePanel";
import { Sheet } from "@/components/Sheet";
import { BottomBar, DemoNote, TopBar } from "@/components/Bars";
import { Toast } from "@/components/Toast";
import type { Session } from "@/lib/demo";
import { useGenie } from "@/lib/useGenie";
import styles from "./page.module.css";

export default function Page() {
  const [session, setSession] = useState<Session | null>(null);
  const [first, setFirst] = useState<FirstScreen>("login");

  // Leaving removes <Shop> from the page, and its cart, chat and order go with it.
  const leave = (next: FirstScreen) => {
    setFirst(next);
    setSession(null);
  };

  // reducedMotion="user": Motion drops all movement when the system asks for less of it.
  return (
    <MotionConfig reducedMotion="user">
      {session ? <Shop session={session} onLeave={leave} /> : <AuthScreen first={first} onEnter={setSession} />}
    </MotionConfig>
  );
}

/** The app itself. It is the same for everybody; only the note at the top belongs to the demo. */
function Shop({ session, onLeave }: { session: Session; onLeave: (next: FirstScreen) => void }) {
  const genie = useGenie(session);
  const [open, setOpen] = useState<"cart" | "profile" | null>(null);
  const close = () => setOpen(null);

  /** The tracking card lives in the chat. This brings it into view. */
  const showOrder = () => {
    close();
    const cards = document.querySelectorAll("[data-order]");
    cards[cards.length - 1]?.scrollIntoView({ behavior: "smooth", block: "center" });
  };

  const toast = <Toast toast={genie.toast} onClose={genie.closeToast} />;

  return (
    <>
      <div className={styles.app}>
        {session.demo && <DemoNote onSignUp={() => onLeave("signup")} />}
        <TopBar genie={genie} onProfile={() => setOpen("profile")} onOrder={showOrder} />
        <main className={styles.chat}>
          <Chat genie={genie} />
          <Composer genie={genie} onEditFood={() => setOpen("profile")} />
        </main>
        <aside className={styles.cart} aria-label="Your cart">
          <CartPanel genie={genie} />
        </aside>
        <BottomBar genie={genie} onCart={() => setOpen("cart")} onOrder={showOrder} />
      </div>

      <AnimatePresence>
        {open === "cart" && (
          <Sheet key="cart" title="Your cart" onClose={close}>
            <CartPanel genie={genie} onLeave={close} />
            {toast /* inside the sheet, because an open dialog blocks everything outside it */}
          </Sheet>
        )}
        {open === "profile" && (
          <Sheet key="profile" title="Your profile" onClose={close}>
            <ProfilePanel genie={genie} onClose={close} onSignOut={() => onLeave("login")} />
          </Sheet>
        )}
      </AnimatePresence>

      <Flights flights={genie.flights} />
      {open !== "cart" && toast}
    </>
  );
}
