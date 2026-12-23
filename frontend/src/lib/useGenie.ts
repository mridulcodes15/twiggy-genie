"use client";
/**
 * The brain of the prototype: all state, and everything a user can do.
 * Components only show what is in here and call its functions.
 *
 * A "turn" is what happens after a message: some activity steps, then a reply, then maybe a card.
 * Each turn is an ordinary async function with pauses, so it reads from top to bottom like a script.
 */
import { useCallback, useEffect, useRef, useState } from "react";
import { cartEta, cartTotal, HIGH_VALUE } from "./cartMath";
import { DEMO_LIMIT_REPLY, DEMO_MESSAGES, type Session } from "./demo";
import { DISHES, findDish, findRestaurant, RESTAURANTS } from "./mockData";
import { whyNot } from "./safety";
import { understand, type Intent } from "./script";
import { ORDER_STEPS, type CartLine, type ChatItem, type NewItem, type Order, type Profile, type Step } from "./types";

export const WORD_MS = 45; // time between two words of a streamed reply
const FLIGHT_MS = 380; // a dish flying into the cart
const ORDER_STEP_MS = 4000; // the demo is much faster than a real kitchen
const OPEN_PLACES = 19; // open restaurants in Pune in the dataset

const wait = (ms: number) => new Promise((resolve) => setTimeout(resolve, ms));

let lastId = 0;
const newId = () => `item-${++lastId}`;

export type Flight = { id: string; dishId: string; from: DOMRect; to: DOMRect };
export type Toast = { id: string; text: string; undo: () => void };

export function useGenie(session: Session) {
  const [profile, setProfile] = useState(session.profile);
  const [items, setItems] = useState<ChatItem[]>([]);
  const [cart, setCart] = useState<CartLine[]>([]);
  const [order, setOrder] = useState<Order | null>(null);
  const [busy, setBusy] = useState(false); // Genie is working: do not start a second turn
  const [sending, setSending] = useState(false); // the order is on its way out: the cart is locked
  const [flights, setFlights] = useState<Flight[]>([]);
  const [cartPulse, setCartPulse] = useState(0); // counts landings; each change makes the cart pulse once
  const [toast, setToast] = useState<Toast | null>(null);

  // A turn takes seconds, and the user can change the cart meanwhile. Functions that are waiting would
  // still see the old values, so they read the newest ones from here.
  const latest = useRef({ profile, items, cart, order });
  useEffect(() => {
    latest.current = { profile, items, cart, order };
  });

  // State changes only on the next render. This changes at once, so a double tap cannot start two turns.
  const locked = useRef(false);
  const messages = useRef(0); // how many the user has sent

  // ---------- Small helpers ----------

  const add = useCallback((item: NewItem) => {
    const id = newId();
    setItems((all) => [...all, { ...item, id } as ChatItem]);
    return id;
  }, []);

  const remove = (id: string) => setItems((all) => all.filter((item) => item.id !== id));

  /** Changes every item of one kind that is still in one status. */
  const setStatus = (kind: "preview" | "bigOrder", from: string, change: object) =>
    setItems((all) =>
      all.map((item) => (item.kind === kind && item.status === from ? ({ ...item, ...change } as ChatItem) : item)),
    );

  /** Genie says something. Waits until the last word has appeared. */
  async function say(text: string) {
    add({ kind: "reply", text });
    await wait(text.split(" ").length * WORD_MS + 150);
  }

  /** Adds one step to an activity list, and ticks it off after a moment. */
  async function runStep(activityId: string, step: Omit<Step, "id" | "status">, result: Step["status"] = "done") {
    const id = newId();
    const changeSteps = (change: (steps: Step[]) => Step[]) =>
      setItems((all) =>
        all.map((item) =>
          item.id === activityId && item.kind === "activity" ? { ...item, steps: change(item.steps) } : item,
        ),
      );
    changeSteps((steps) => [...steps, { ...step, id, status: "running" }]);
    await wait(750);
    changeSteps((steps) => steps.map((s) => (s.id === id ? { ...s, status: result } : s)));
    await wait(200);
    return id;
  }

  /** Runs one turn, and makes sure that only one runs at a time. */
  async function turn(play: () => Promise<void>) {
    if (locked.current) return;
    locked.current = true;
    setBusy(true);
    try {
      await play();
    } finally {
      locked.current = false;
      setBusy(false);
    }
  }

  // ---------- Cart ----------

  /** Every cart change goes through here. A second yes counts only for the exact cart it was asked about. */
  function changeCart(change: (lines: CartLine[]) => CartLine[]) {
    setCart(change);
    setStatus("bigOrder", "open", { status: "old" });
    setStatus("preview", "waiting", { status: "open" });
  }

  /** Lets the dish fly from `source` to whichever cart is on screen, then adds it. */
  async function flyIntoCart(dishId: string, quantity: number, source: Element | null) {
    const targets = [...document.querySelectorAll<HTMLElement>("[data-cart-target]")];
    const target = targets.find((element) => element.offsetParent !== null); // offsetParent is null when hidden
    const calm = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    if (source && target && !calm) {
      const flight = { id: newId(), dishId, from: source.getBoundingClientRect(), to: target.getBoundingClientRect() };
      setFlights((all) => [...all, flight]);
      await wait(FLIGHT_MS);
      setFlights((all) => all.filter((f) => f.id !== flight.id));
    }
    changeCart((lines) =>
      lines.some((line) => line.dishId === dishId)
        ? lines.map((line) => (line.dishId === dishId ? { ...line, quantity: line.quantity + quantity } : line))
        : [...lines, { dishId, quantity }],
    );
    setCartPulse((n) => n + 1);
  }

  /** The "Add" button on a dish. The server would refuse these two cases, so the mock does too. */
  function addDish(dishId: string, source: Element | null, quantity = 1) {
    const { cart, profile } = latest.current;
    const dish = findDish(dishId);
    const reason = whyNot(dish, profile);
    if (reason) return void add({ kind: "refusal", dishId, reason, alternativeId: findAlternative(dishId, profile) });
    if (cart.length > 0 && findDish(cart[0].dishId).restaurantId !== dish.restaurantId)
      return void add({ kind: "switch", dishId, quantity });
    void flyIntoCart(dishId, quantity, source);
  }

  /** "Start a new cart": throw the old one away and add the dish. */
  function switchKitchen(item: ChatItem & { kind: "switch" }, source: Element | null) {
    remove(item.id);
    changeCart(() => []);
    void flyIntoCart(item.dishId, item.quantity, source);
  }

  const setQuantity = (dishId: string, quantity: number) =>
    changeCart((lines) => lines.map((line) => (line.dishId === dishId ? { ...line, quantity } : line)));

  function removeDish(dishId: string) {
    const before = cart;
    changeCart((lines) => lines.filter((line) => line.dishId !== dishId));
    setToast({ id: newId(), text: `Removed ${findDish(dishId).name}`, undo: () => changeCart(() => before) });
  }

  // The toast leaves by itself.
  useEffect(() => {
    if (!toast) return;
    const timer = setTimeout(() => setToast(null), 6000);
    return () => clearTimeout(timer);
  }, [toast]);

  // ---------- Conversation ----------

  function send(text: string) {
    if (locked.current || !text.trim()) return;
    add({ kind: "user", text });
    messages.current += 1;
    // Only the server can really enforce this. In stage 4 the chat endpoint counts, and sends the same reply.
    if (session.demo && messages.current > DEMO_MESSAGES) return void turn(() => say(DEMO_LIMIT_REPLY));
    void turn(() => answer(understand(text), text));
  }

  async function answer(intent: Intent, text: string) {
    await wait(300);
    if (intent.type === "order") return orderDish(intent);
    if (intent.type === "browse") return browse(intent);
    if (intent.type === "yes") return sayYes();
    if (intent.type === "change") return say("Sure. Change the amounts in your cart, or just tell me what you'd like instead.");
    if (intent.type === "double") return doubleLast();
    if (intent.type === "cancel") return cancelOrder();
    if (intent.type === "track") {
      if (!latest.current.order) return say("There's no order on the way yet. Shall we fix that?");
      add({ kind: "order" });
      return;
    }
    if (intent.type === "error") return void add({ kind: "error", retryText: "Something spicy under ₹300, no peanuts" });
    await say("I didn't quite get that. Name a dish or a mood, like “something spicy” or “veg dinner for two”.");
  }

  /** The two steps that nearly every request starts with. */
  async function findPlace(restaurantId: string, search: object) {
    const place = findRestaurant(restaurantId);
    const activityId = add({ kind: "activity", steps: [] });
    await runStep(activityId, {
      tool: "search_restaurants",
      doing: `Checking open places in ${latest.current.profile.city}`,
      done: `Checked ${OPEN_PLACES} open places in ${latest.current.profile.city}`,
      input: search,
      output: { restaurants: RESTAURANTS.map((r) => ({ id: r.id, name: r.name, rating: r.rating })) },
    });
    const menu = DISHES.filter((dish) => dish.restaurantId === restaurantId);
    await runStep(activityId, {
      tool: "get_menu",
      doing: `Opening the menu at ${place.name}`,
      done: `Opened the menu at ${place.name}`,
      input: { restaurant_id: restaurantId },
      output: { dishes: menu.map((dish) => ({ id: dish.id, name: dish.name, price: dish.price })) },
    });
    return activityId;
  }

  async function orderDish({ dishId, quantity, search, reply }: Intent & { type: "order" }) {
    const dish = findDish(dishId);
    const activityId = await findPlace(dish.restaurantId, search);
    const step = { tool: "add_to_cart" as const, input: { dish_id: dishId, quantity } };

    // Unsafe: the server refuses, whatever the model wanted.
    const reason = whyNot(dish, latest.current.profile);
    if (reason) {
      await runStep(
        activityId,
        { ...step, doing: `Adding ${dish.name}`, done: `Kept ${dish.name} out of your cart`, output: { error: reason } },
        "refused",
      );
      add({ kind: "refusal", dishId, reason, alternativeId: findAlternative(dishId, latest.current.profile) });
      return;
    }

    // One cart, one kitchen.
    const { cart } = latest.current;
    if (cart.length > 0 && findDish(cart[0].dishId).restaurantId !== dish.restaurantId) {
      add({ kind: "switch", dishId, quantity });
      return;
    }

    const stepId = await runStep(activityId, {
      ...step,
      doing: `Adding ${quantity} × ${dish.name}`,
      done: `Added ${quantity} × ${dish.name}`,
      output: { dish_id: dishId, quantity, line_total: dish.price * quantity },
    });
    await flyIntoCart(dishId, quantity, document.getElementById(stepId));
    await say(reply);
    openPreview();
  }

  async function browse({ restaurantId, dishIds, reply }: Intent & { type: "browse" }) {
    await findPlace(restaurantId, { cuisine: findRestaurant(restaurantId).cuisine });
    await say(reply);
    const loading = add({ kind: "loading" });
    await wait(700);
    remove(loading);
    add({
      kind: "dishes",
      restaurantId,
      dishIds: dishIds ?? DISHES.filter((dish) => dish.restaurantId === restaurantId).map((dish) => dish.id),
    });
  }

  async function doubleLast() {
    const last = latest.current.cart.at(-1);
    if (!last) return say("Two of what? Pick a dish first and I'll double it.");
    setQuantity(last.dishId, last.quantity * 2);
    await say(`Done. That's ${last.quantity * 2} × ${findDish(last.dishId).name} now.`);
    openPreview();
  }

  // ---------- Ordering ----------

  /** Shows the cart as a ticket in the chat. Only the newest ticket can be used. */
  function openPreview() {
    setStatus("bigOrder", "open", { status: "old" });
    setStatus("preview", "waiting", { status: "old" });
    setStatus("preview", "open", { status: "old" });
    add({ kind: "preview", status: "open" });
  }

  /** The button and the typed word "yes" both end up here. */
  async function sayYes() {
    const { items, cart, profile } = latest.current;
    const second = items.some((item) => item.kind === "bigOrder" && item.status === "open");
    const first = items.some((item) => item.kind === "preview" && item.status === "open");
    if (cart.length === 0 || (!first && !second)) return say("Nothing to order just yet. What are you in the mood for?");
    if (cart.some((line) => whyNot(findDish(line.dishId), profile)))
      return say("One dish no longer fits your food rules. Take it out and we're good to go.");

    const total = cartTotal(cart);
    const activityId = add({ kind: "activity", steps: [] });

    // Above ₹2,000 the first yes orders nothing. The server hands out a second id, and we ask again.
    if (total > HIGH_VALUE && !second) {
      await runStep(activityId, {
        tool: "place_order",
        doing: "Sending your order",
        done: "Held it back: big orders need one more yes",
        input: { confirmation_id: "first-id" },
        output: { placed: false, confirmation_id: "second-id" },
      });
      setStatus("preview", "open", { status: "waiting" });
      add({ kind: "bigOrder", status: "open" });
      return;
    }

    setSending(true);
    await runStep(activityId, {
      tool: "place_order",
      doing: "Sending your order to the kitchen",
      done: "Sent your order to the kitchen",
      input: { confirmation_id: second ? "second-id" : "first-id" },
      output: { placed: true, order_id: 1024, status: "PLACED" },
    });
    const placed = { status: "placed", placedLines: cart };
    setStatus("bigOrder", "open", placed);
    setStatus("preview", second ? "waiting" : "open", second ? { status: "old" } : placed);
    setOrder({ id: 1024, lines: cart, total, etaMinutes: cartEta(cart), step: 0, cancelled: false });
    setCart([]);
    setSending(false);
    await wait(500); // time to enjoy the stamp
    add({ kind: "order" });
  }

  const confirm = () => void turn(sayYes);
  const checkOrder = () => void turn(async () => openPreview());

  async function cancelOrder() {
    const { order } = latest.current;
    if (!order || order.cancelled) return say("There's no order to cancel.");
    if (order.step > 1) return say("The kitchen has started cooking, so it's too late to cancel. Sorry about that.");
    setOrder({ ...order, cancelled: true });
    await say("Cancelled. I've told the kitchen.");
  }

  // The order moves by itself, one step at a time.
  useEffect(() => {
    if (!order || order.cancelled || order.step >= ORDER_STEPS.length - 1) return;
    const timer = setTimeout(() => setOrder({ ...order, step: order.step + 1 }), ORDER_STEP_MS);
    return () => clearTimeout(timer);
  }, [order]);

  return {
    profile, items, cart, order, busy, sending, flights, cartPulse, toast,
    saveProfile: (newProfile: Profile) => {
      setProfile(newProfile);
      changeCart((lines) => lines); // a new address, location or budget also needs a new yes
    },
    send, addDish, switchKitchen, setQuantity, removeDish, confirm, checkOrder,
    askChange: () => void turn(() => answer({ type: "change" }, "")),
    cancelOrder: () => void turn(cancelOrder),
    dismiss: remove,
    closeToast: () => setToast(null),
  };
}

export type Genie = ReturnType<typeof useGenie>;

/** A safe dish from the same kitchen: the one with the fewest allergens, then the best rated. */
function findAlternative(dishId: string, profile: Profile): string | null {
  const kitchen = findDish(dishId).restaurantId;
  const safe = DISHES.filter((dish) => dish.restaurantId === kitchen && !whyNot(dish, profile));
  safe.sort((a, b) => a.allergens.length - b.allergens.length || b.rating - a.rating);
  return safe[0]?.id ?? null;
}
