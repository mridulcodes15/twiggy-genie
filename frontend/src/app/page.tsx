"use client";
/** The whole app is one page: sign in first, then the chat with the cart next to it. */
import { AnimatePresence, MotionConfig } from "motion/react";
import { useEffect, useState } from "react";
import { AuthScreen, type FirstScreen } from "@/components/AuthScreen";
import { CartPanel } from "@/components/CartPanel";
import { CartQuestion } from "@/components/CartQuestion";
import { Chat } from "@/components/Chat";
import { Composer } from "@/components/Composer";
import { Flights } from "@/components/Flights";
import { FoodPanel } from "@/components/FoodPanel";
import { OrdersPanel } from "@/components/PastOrders";
import { PlacePanel } from "@/components/PlacePanel";
import { ProfilePanel } from "@/components/ProfilePanel";
import { Sheet } from "@/components/Sheet";
import { BottomBar, DemoNote, TopBar } from "@/components/Bars";
import { Toast } from "@/components/Toast";
import { api } from "@/lib/api";
import type { User } from "@/lib/types";
import { type Panel, useGenie } from "@/lib/useGenie";
import styles from "./page.module.css";

const TITLES: Record<Panel, string> = {
  cart: "Your cart", place: "Where are you?", food: "What do you eat?", unfit: "What to do with your cart", profile: "Your profile",
  orders: "Your orders",
};

export default function Page() {
  const [user, setUser] = useState<User | null | "checking">("checking");
  const [first, setFirst] = useState<FirstScreen>("login");

  // Reloading the page keeps you signed in, as long as the tab stays open.
  useEffect(() => {
    api.resume().then(setUser);
  }, []);

  // Leaving removes <Shop> from the page, and its cart, chat and order go with it.
  const leave = (next: FirstScreen) => {
    api.signOut();
    setFirst(next);
    setUser(null);
  };

  // reducedMotion="user": Motion drops all movement when the system asks for less of it.
  return (
    <MotionConfig reducedMotion="user">
      {user === "checking" ? null : user ? <Shop user={user} onLeave={leave} /> : <AuthScreen first={first} onEnter={setUser} />}
    </MotionConfig>
  );
}

/** The app itself. It is the same for everybody, in the demo and with an account. */
function Shop({ user, onLeave }: { user: User; onLeave: (next: FirstScreen) => void }) {
  const genie = useGenie(user, () => onLeave("login"));

  /** The tracking card lives in the chat. This brings it into view. */
  const showOrder = () => {
    genie.closePanel();
    genie.findOrder(); // a new card comes into view by itself
    const cards = document.querySelectorAll("[data-order]");
    cards[cards.length - 1]?.scrollIntoView({ behavior: "smooth", block: "center" });
  };

  const toast = <Toast toast={genie.toast} onClose={genie.closeToast} />;

  return (
    <>
      <div className={styles.app}>
        <DemoNote onSignUp={user.is_demo ? () => onLeave("signup") : undefined} />
        <TopBar genie={genie} onOrder={showOrder} />
        <main className={styles.chat}>
          <Chat genie={genie} />
          <Composer genie={genie} />
        </main>
        <aside className={styles.cart} aria-label="Your cart">
          <CartPanel genie={genie} />
        </aside>
        <BottomBar genie={genie} onOrder={showOrder} />
      </div>

      <AnimatePresence>
        {genie.panel && (
          <Sheet key={genie.panel} title={TITLES[genie.panel]} onClose={genie.closePanel}>
            {genie.panel === "cart" && <CartPanel genie={genie} onLeave={genie.closePanel} />}
            {genie.panel === "orders" && <OrdersPanel genie={genie} />}
            {genie.panel === "place" && <PlacePanel genie={genie} />}
            {genie.panel === "food" && <FoodPanel genie={genie} />}
            {genie.panel === "unfit" && <CartQuestion genie={genie} />}
            {genie.panel === "profile" && <ProfilePanel genie={genie} onSignOut={() => onLeave("login")} />}
            {toast /* inside the sheet, because an open dialog blocks everything outside it */}
          </Sheet>
        )}
      </AnimatePresence>

      <Flights flights={genie.flights} />
      {!genie.panel && toast}
    </>
  );
}
