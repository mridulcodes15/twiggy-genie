"use client";
/**
 * All state of the app, and everything a user can do. Components only show what is in here.
 *
 * Nothing is decided here: prices, delivery times, what is safe and what gets ordered come from the server.
 * A "turn" is what happens after a message: the server sends events, and handle() puts each one on the screen.
 */
import { useEffect, useRef, useState } from "react";
import { api } from "./api";
import { EMPTY_CART, splitName } from "./labels";
import { ApiError } from "./server";
import type {
  Cart, ChatEvent, ChatItem, Location, MenuDish, NewItem, Order, Profile, Restaurant, SearchResponse, Step,
  Suggestion, TicketStatus, User,
} from "./types";

const FLIGHT_MS = 380; // a dish flying into the cart
const ORDER_CHECK_MS = 3000;
const PLACES_WITH_DISHES = 3; // shown after a search

const wait = (ms: number) => new Promise((resolve) => setTimeout(resolve, ms));

let lastId = 0;
const newId = () => `item-${++lastId}`;

export type Flight = { id: string; dish: string; cuisine: string; from: DOMRect; to: DOMRect };
export type Toast = { id: string; text: string; undo: () => void };

/** What we need to remember while one answer arrives. */
type Turn = {
  text: string; // the user's message, for "try again"
  replyId: string | null; // the bubble that is being written. Any other event closes it.
  activityId: string | null;
  added: { dishId: string; stepId: string } | null; // flies into the cart with the next "cart" event
  found: { place: Restaurant; dishes: MenuDish[] }[]; // to choose from, if Genie did not choose itself
  acted: boolean; // the cart, a preview or an order changed
  ordering: boolean; // the user said yes
};

export function useGenie(startUser: User, onSignedOut: () => void) {
  const [user, setUser] = useState(startUser);
  const [items, setItems] = useState<ChatItem[]>([]);
  const [cart, setCart] = useState<Cart>(EMPTY_CART);
  const [order, setOrder] = useState<Order | null>(null); // the latest one
  // For the empty chat. `rules` says for which city and food rules it was loaded.
  const [welcome, setWelcome] = useState<{ rules: string; places: SearchResponse; suggestions: Suggestion[] } | null>(null);
  const [busy, setBusy] = useState(false); // Genie is working: do not start a second turn
  const [changing, setChanging] = useState(false); // the cart is being changed or ordered: its buttons rest
  const [flights, setFlights] = useState<Flight[]>([]);
  const [cartPulse, setCartPulse] = useState(0); // counts landings; each change makes the cart pulse once
  const [toast, setToast] = useState<Toast | null>(null);

  // State changes only on the next render. These change at once, so a double tap cannot do anything twice.
  const inTurn = useRef(false);
  const inChange = useRef(false);

  // A new id each time the page opens. An old preview that nobody can see any more can then not be ordered.
  const [conversationId] = useState(() => crypto.randomUUID());

  // ---------- Small helpers ----------

  function add(item: NewItem): string {
    const id = newId();
    setItems((all) => [...all, { ...item, id } as ChatItem]);
    return id;
  }
  const remove = (id: string) => setItems((all) => all.filter((item) => item.id !== id));
  const say = (text: string) => add({ kind: "reply", text });

  /** Moves every ticket that is in one of the states `from`. */
  const moveTickets = (from: TicketStatus[], to: TicketStatus) =>
    setItems((all) =>
      all.map((item) => (item.kind === "preview" && from.includes(item.status) ? { ...item, status: to } : item)),
    );

  const changeSteps = (activityId: string, change: (steps: Step[]) => Step[]) =>
    setItems((all) =>
      all.map((item) => (item.id === activityId && item.kind === "activity" ? { ...item, steps: change(item.steps) } : item)),
    );

  /** The newest state of an order, in the bar at the top and on all its cards. */
  function showOrder(order: Order) {
    setOrder(order);
    setItems((all) => all.map((item) => (item.kind === "order" && item.order.id === order.id ? { ...item, order } : item)));
  }

  /** The words for the user. An expired login ends the visit. */
  function explain(error: unknown): string {
    if (!(error instanceof ApiError)) throw error; // a mistake in our own code should stay visible
    if (error.status === 401) onSignedOut();
    return error.message;
  }

  // ---------- When the page opens, and when the food rules or the city change ----------

  useEffect(() => {
    api.cart().then(setCart, () => {});
  }, []);

  const rules = [user.city, user.diet, user.latitude, ...user.allergens].join();
  useEffect(() => {
    let outdated = false; // a slow answer for the old city must not replace the new one
    // Both at once: if one came later, it would push the other away under somebody's finger.
    Promise.all([api.openPlaces(), api.suggestions()]).then(
      ([places, suggestions]) => !outdated && setWelcome({ rules, places, suggestions }),
      () => {},
    );
    return () => {
      outdated = true;
    };
  }, [rules]);

  // The order moves by itself on the server. We look every few seconds until it is finished.
  const moving = order && order.status !== "DELIVERED" && order.status !== "CANCELLED" ? order.id : null;
  useEffect(() => {
    if (moving === null) return;
    const timer = setInterval(() => {
      if (!document.hidden) api.order(moving).then(showOrder, () => {}); // if it fails, the next look is soon
    }, ORDER_CHECK_MS);
    return () => clearInterval(timer);
  }, [moving]);

  // The toast leaves by itself.
  useEffect(() => {
    if (!toast) return;
    const timer = setTimeout(() => setToast(null), 6000);
    return () => clearTimeout(timer);
  }, [toast]);

  // ---------- Conversation ----------

  async function send(text: string) {
    if (inTurn.current || !text.trim()) return;
    inTurn.current = true;
    setBusy(true);
    add({ kind: "user", text });
    moveTickets(["open", "changed"], "waiting"); // any message closes the open preview

    const turn: Turn = { text, replyId: null, activityId: null, added: null, found: [], acted: false, ordering: false };
    try {
      await api.chat(text, conversationId, (event) => handle(event, turn));
      if (!turn.acted) for (const { place, dishes } of turn.found) add({ kind: "dishes", place, dishes });
    } catch (error) {
      const message = explain(error);
      // A limit is a normal answer. After a lost connection or "still busy" it makes sense to try again.
      if (error instanceof ApiError && [0, 409, 500].includes(error.status)) {
        add({ kind: "error", message, retryText: text });
        api.cart().then(setCart, () => {}); // the turn may have finished on the server
      } else say(message);
    } finally {
      moveTickets(["waiting"], "old");
      setChanging(false);
      inTurn.current = false;
      setBusy(false);
    }
  }

  async function handle({ event, data }: ChatEvent, turn: Turn) {
    if (event === "text") {
      if (turn.replyId) {
        const id = turn.replyId;
        setItems((all) =>
          all.map((item) => (item.id === id && item.kind === "reply" ? { ...item, text: item.text + data.text } : item)),
        );
      } else {
        turn.replyId = say(data.text);
        turn.activityId = null; // later steps belong below these words
      }
      return;
    }
    if (event === "text_reset" && turn.replyId) remove(turn.replyId);
    turn.replyId = null;

    switch (event) {
      case "tool_start": {
        if (data.tool === "place_order") {
          turn.ordering = true;
          setChanging(true);
        }
        turn.activityId ??= add({ kind: "activity", steps: [] });
        const step: Step = { id: `${turn.activityId}-${data.id}`, tool: data.tool, summary: data.summary, status: "running" };
        changeSteps(turn.activityId, (steps) => [...steps, step]);
        break;
      }
      case "tool_end": {
        const id = `${turn.activityId}-${data.id}`;
        // No green tick for a search that found nothing.
        const found = (data.details.output as Partial<SearchResponse>).restaurants;
        const heldBack = !data.ok || found?.length === 0;
        const change = { summary: data.summary, details: data.details, status: heldBack ? "refused" : "done" } as const;
        changeSteps(turn.activityId!, (steps) => steps.map((step) => (step.id === id ? { ...step, ...change } : step)));
        if (data.ok) readResult(data.tool, data.details, id, turn);
        break;
      }
      case "cart":
        turn.acted ||= turn.added !== null;
        if (turn.added) {
          const { dishId, stepId } = turn.added;
          turn.added = null;
          const name = data.items.find((line) => line.dish_id === dishId)?.name;
          if (name) await fly(name, data.restaurant!.cuisine, document.getElementById(stepId));
          setCartPulse((n) => n + 1);
        }
        setCart(data);
        break;
      case "preview":
        turn.acted = true;
        turn.activityId = null; // what comes next belongs below the ticket
        moveTickets(data.is_second_question ? ["waiting"] : ["held"], data.is_second_question ? "held" : "old");
        add({ kind: "preview", status: "open", preview: data });
        break;
      case "order":
        turn.acted = true;
        turn.activityId = null;
        setChanging(false);
        showOrder(data);
        if (turn.ordering) {
          moveTickets(["waiting"], "placed");
          await wait(500); // time to enjoy the stamp
        }
        add({ kind: "order", order: data });
        break;
      case "profile":
        setUser((user) => ({ ...user, ...data }));
        break;
      case "error":
        add({ kind: "error", message: data.message, retryText: data.can_retry ? turn.text : null });
        break;
    }
  }

  /** Some tool results are worth more than one line. */
  function readResult(tool: string, { input, output }: { input: object; output: object }, stepId: string, turn: Turn) {
    if (tool === "add_to_cart") turn.added = { dishId: (input as { dish_id: string }).dish_id, stepId };
    if (tool === "get_menu") {
      const { restaurant, dishes } = output as { restaurant: Restaurant; dishes: MenuDish[] };
      turn.found = [{ place: restaurant, dishes }];
    }
    if (tool === "search_restaurants") {
      const { restaurants, refused_dish } = output as SearchResponse;
      turn.found = restaurants.slice(0, PLACES_WITH_DISHES).map((place) => ({ place, dishes: place.dishes }));
      if (refused_dish) {
        turn.activityId = null;
        add({ kind: "refusal", dish: refused_dish });
      }
    }
  }

  /** Lets a dish fly from `source` to whichever cart is on screen. */
  async function fly(fullName: string, cuisine: string, source: Element | null) {
    const targets = [...document.querySelectorAll<HTMLElement>("[data-cart-target]")];
    const target = targets.find((element) => element.offsetParent !== null); // offsetParent is null when hidden
    const calm = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    if (!source || !target || calm) return;
    const from = source.getBoundingClientRect();
    const flight = { id: newId(), dish: splitName(fullName).name, cuisine, from, to: target.getBoundingClientRect() };
    setFlights((all) => [...all, flight]);
    await wait(FLIGHT_MS);
    setFlights((all) => all.filter((f) => f.id !== flight.id));
  }

  // ---------- Buttons: they call the shop directly, and Genie sees the result with the next message ----------

  /** Runs one change of the cart. Returns the error, or null if it worked. */
  async function changeCart(action: () => Promise<Cart>): Promise<unknown> {
    if (inChange.current) return null;
    inChange.current = true;
    setChanging(true);
    try {
      setCart(await action());
      moveTickets(["open"], "changed"); // the server also refuses a yes to a cart that has changed
      return null;
    } catch (error) {
      return error;
    } finally {
      inChange.current = false;
      setChanging(false);
    }
  }

  /** Same, but simply tells the user if it did not work. */
  const tryChange = async (action: () => Promise<Cart>) => {
    const error = await changeCart(action);
    if (error) say(explain(error));
  };

  async function addDish(dish: MenuDish, place: Restaurant, source: Element | null) {
    const error = await changeCart(async () => {
      const cart = await api.addDish(dish.id, 1);
      await fly(dish.name, place.cuisine, source);
      setCartPulse((n) => n + 1);
      return cart;
    });
    if (!error) return;
    const otherKitchen = error instanceof ApiError && error.status === 409 && cart.restaurant && cart.restaurant.id !== place.id;
    if (otherKitchen) add({ kind: "switch", dish, place });
    else say(explain(error));
  }

  /** "Start a new cart": empty the old one, then add the dish. */
  async function switchKitchen(item: ChatItem & { kind: "switch" }) {
    remove(item.id);
    await tryChange(async () => {
      for (const line of cart.items) await api.removeDish(line.dish_id);
      return api.addDish(item.dish.id, 1);
    });
    setCartPulse((n) => n + 1);
  }

  async function removeDish(dishId: string) {
    const line = cart.items.find((item) => item.dish_id === dishId)!;
    await tryChange(() => api.removeDish(dishId));
    const undo = () => void tryChange(() => api.addDish(dishId, line.quantity));
    setToast({ id: newId(), text: `Removed ${[line.name, line.option].filter(Boolean).join(", ")}`, undo });
  }

  /** The menu needs no AI, so this costs none of the free messages. */
  async function openMenu(place: Restaurant) {
    const loading = add({ kind: "loading" });
    try {
      const { restaurant, dishes } = await api.menu(place.id);
      add({ kind: "dishes", place: restaurant, dishes });
    } catch (error) {
      say(explain(error));
    }
    remove(loading);
  }

  async function cancelOrder(id: number) {
    try {
      showOrder(await api.cancelOrder(id));
    } catch (error) {
      say(explain(error));
    }
  }

  /** Any change of the profile. Returns what went wrong, or null. */
  async function changeUser(action: () => Promise<User>): Promise<string | null> {
    try {
      setUser(await action());
      setCart(await api.cart()); // times and problems depend on the profile
      moveTickets(["open"], "changed");
      return null;
    } catch (error) {
      return explain(error);
    }
  }

  return {
    // null while loading. Never the restaurants of the old city under the name of the new one.
    welcome: welcome?.rules === rules ? welcome : null,
    user, items, cart, order, busy, changing, flights, cartPulse, toast,
    send: (text: string) => void send(text),
    confirm: () => void send("yes"),
    checkOrder: () => void send("Check my order"),
    addDish, switchKitchen, removeDish, openMenu, cancelOrder,
    setQuantity: (dishId: string, quantity: number) => void tryChange(() => api.setQuantity(dishId, quantity)),
    dismiss: remove,
    saveProfile: (profile: Profile) => changeUser(() => api.saveProfile(profile)),
    shareLocation: (location: Location) => changeUser(() => api.shareLocation(location)),
    removeLocation: () => changeUser(() => api.removeLocation()),
    closeToast: () => setToast(null),
  };
}

export type Genie = ReturnType<typeof useGenie>;
