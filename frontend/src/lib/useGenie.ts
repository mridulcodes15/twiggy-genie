"use client";
/**
 * All state of the app, and everything a user can do. Components only show what is in here.
 *
 * Nothing is decided here: prices, delivery times, what is safe and what gets ordered come from the server.
 * A "turn" is what happens after a message: the server sends events, and handle() puts each one on the screen.
 */
import { useEffect, useRef, useState } from "react";
import { api } from "./api";
import { allergenLabel, cartTrouble, EMPTY_CART, splitName } from "./labels";
import { loadChat, saveChat } from "./memory";
import { isMoving, latest, toFollow, withNews } from "./orders";
import { ApiError } from "./server";
import type {
  Cart, ChatEvent, ChatItem, Location, MenuDish, NewItem, Order, ProfileChange, Restaurant, SearchResponse, Step,
  Suggestion, TicketStatus, UnsafeOrder, User,
} from "./types";
import { useVoice } from "./useVoice";

const FLIGHT_MS = 380; // a dish flying into the cart
const ORDER_CHECK_MS = 3000;
const PLACES_WITH_DISHES = 3; // shown after a search
const LOAD_AGAIN_MS = 3000;

const wait = (ms: number) => new Promise((resolve) => setTimeout(resolve, ms));

const newId = () => `item-${crypto.randomUUID()}`; // no counter: after a reload it would start at 1 again

/** What lies over the page. "unfit" asks what to do with a cart that does not fit any more. */
export type Panel = "cart" | "profile" | "orders" | "place" | "food" | "unfit";
export type Flight = { id: string; dish: string; cuisine: string; from: DOMRect; to: DOMRect };
export type Toast = { id: string; text: string; undo: () => void };

/** What we need to remember while one answer arrives. */
type Turn = {
  text: string; // the user's message, for "try again"
  confidence?: number; // only if it was spoken: how sure the browser is about the words
  said: string[]; // Genie's answers, to read them aloud
  replyId: string | null; // the bubble that is being written. Any other event closes it.
  activityId: string | null;
  added: { dishId: string; stepId: string } | null; // flies into the cart with the next "cart" event
  found: { place: Restaurant; dishes: MenuDish[] }[]; // to choose from, if Genie did not choose itself
  acted: boolean; // the cart, a preview or an order changed
  ordering: boolean; // the user said yes
};

export function useGenie(startUser: User, onSignedOut: () => void) {
  const [user, setUser] = useState(startUser);
  const [saved] = useState(() => loadChat(startUser.id)); // the chat from before a reload, or null
  const [items, setItems] = useState<ChatItem[]>(saved?.items ?? []);
  const [cart, setCart] = useState<Cart>(EMPTY_CART);
  const [order, setOrder] = useState<Order | null>(null); // the latest one, if it was not finished when the page opened
  const [orders, setOrders] = useState<Order[]>([]); // for "Your orders", the newest first
  // For the empty chat. `rules` says for which city and food rules it was loaded.
  const [welcome, setWelcome] = useState<{ rules: string; places: SearchResponse; suggestions: Suggestion[] } | null>(null);
  const [busy, setBusy] = useState(false); // Genie is working: do not start a second turn
  const [changing, setChanging] = useState(false); // the cart is being changed or ordered: its buttons rest
  const [flights, setFlights] = useState<Flight[]>([]);
  const [cartPulse, setCartPulse] = useState(0); // counts landings; each change makes the cart pulse once
  const [toast, setToast] = useState<Toast | null>(null);
  const voice = useVoice();
  const [panel, setPanel] = useState<Panel | null>(null);
  const [before, setBefore] = useState<User | null>(null); // as it was before the last tap, for "Go back to Mumbai"
  const askAboutCart = useRef(false); // when the open panel closes
  const warned = useRef(new Set<string>()); // each warning about an order comes once

  // State changes only on the next render. These change at once, so a double tap cannot do anything twice.
  const inTurn = useRef(false);
  const inChange = useRef(false);

  // The same conversation goes on after a reload, but the first message tells the server about the reload. A preview from
  // before it can then not be ordered: the server shows it once more.
  const [conversationId] = useState(() => saved?.conversationId ?? crypto.randomUUID());
  const afterReload = useRef(saved !== null);

  useEffect(() => saveChat({ userId: startUser.id, conversationId, items, busy }), [items, busy]);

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
    setOrder((current) => latest(current, order));
    setOrders((all) => withNews(all, order));
    setItems((all) => all.map((item) => (item.kind === "order" && item.order.id === order.id ? { ...item, order } : item)));
  }

  async function loadOrders() {
    const orders = await api.orders();
    setOrders(orders);
    return orders;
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
    // Somebody who comes back, or reloads the page, must see the food that is on its way.
    loadOrders().then((orders) => orders.filter(isMoving).forEach(showOrder), () => {});
  }, []);

  const rules = [user.city, user.diet, user.latitude, ...user.allergens].join();
  useEffect(() => {
    let outdated = false; // a slow answer for the old city must not replace the new one
    let timer: ReturnType<typeof setTimeout>;
    // Both at once: if one came later, it would push the other away under somebody's finger.
    const load = () =>
      Promise.all([api.openPlaces(), api.suggestions()]).then(
        ([places, suggestions]) => !outdated && setWelcome({ rules, places, suggestions }),
        () => {
          if (!outdated) timer = setTimeout(load, LOAD_AGAIN_MS);
        },
      );
    void load();
    void refreshMenus(() => outdated);
    return () => {
      outdated = true;
      clearTimeout(timer);
    };
  }, [rules]);

  /** Menus that are in the chat already follow the new food rules too. A menu of another city says so itself. */
  async function refreshMenus(outdated: () => boolean) {
    const shown = new Set(items.flatMap((item) => (item.kind === "dishes" && item.place.city === user.city ? [item.place.id] : [])));
    for (const placeId of shown) {
      const fresh = await api.menu(placeId).catch(() => null);
      if (outdated()) return;
      const now = new Map(fresh?.dishes.map((dish) => [dish.id, dish]));
      setItems((all) =>
        all.map((item) =>
          item.kind === "dishes" && item.place.id === placeId
            ? { ...item, dishes: item.dishes.map((dish) => now.get(dish.id) ?? dish) } : item),
      );
    }
  }

  // Orders move by themselves on the server. We look every few seconds until all of them are finished.
  const moving = toFollow(order, items).join();
  useEffect(() => {
    if (!moving) return;
    const timer = setInterval(() => {
      if (document.hidden) return;
      for (const id of moving.split(",")) api.order(Number(id)).then(showOrder, () => {}); // if it fails, the next look is soon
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

  /** `confidence` marks a spoken message. Only the answer to such a message is read aloud. */
  async function send(text: string, confidence?: number) {
    if (inTurn.current || !text.trim()) return;
    inTurn.current = true;
    setBusy(true);
    voice.stop();
    add({ kind: "user", text });
    moveTickets(["open", "changed", "reloaded"], "waiting"); // any message closes the open preview

    const turn: Turn = {
      text, confidence, said: [], replyId: null, activityId: null, added: null, found: [], acted: false, ordering: false,
    };
    try {
      await api.chat(text, conversationId, (event) => handle(event, turn), afterReload.current, confidence);
      afterReload.current = false; // only now: a message that did not arrive has told the server nothing
      if (!turn.acted) for (const { place, dishes } of turn.found) add({ kind: "dishes", place, dishes });
    } catch (error) {
      const message = explain(error);
      turn.said.push(message);
      // A limit is a normal answer. After a lost connection or "still busy" it makes sense to try again.
      if (error instanceof ApiError && [0, 409, 500].includes(error.status)) {
        add({ kind: "error", message, retryText: text, confidence });
        api.cart().then(setCart, () => {}); // the turn may have finished on the server
      } else say(message);
    } finally {
      moveTickets(["waiting"], "old");
      setChanging(false);
      inTurn.current = false;
      setBusy(false);
    }
    if (confidence !== undefined) voice.read(turn.said.join("\n"));
  }

  /** The microphone button. What was heard becomes an ordinary message, and the server applies its ordinary rules. */
  function talk() {
    if (!inTurn.current) voice.listen((words, confidence) => void send(words, confidence));
  }

  async function handle({ event, data }: ChatEvent, turn: Turn) {
    if (event === "text") {
      if (turn.replyId) {
        const id = turn.replyId;
        turn.said[turn.said.length - 1] += data.text;
        setItems((all) =>
          all.map((item) => (item.id === id && item.kind === "reply" ? { ...item, text: item.text + data.text } : item)),
        );
      } else {
        turn.replyId = say(data.text);
        turn.said.push(data.text);
        turn.activityId = null; // later steps belong below these words
      }
      return;
    }
    if (event === "text_reset" && turn.replyId) {
      remove(turn.replyId);
      turn.said.pop();
    }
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
      case "past_orders":
        add({ kind: "past", orders: data.orders });
        break;
      case "replace_cart":
        add({ kind: "replace", orderId: data.order_id });
        break;
      case "food_choice":
        add({ kind: "food" });
        break;
      case "error":
        turn.said.push(data.message);
        add({ kind: "error", message: data.message, retryText: data.can_retry ? turn.text : null, confidence: turn.confidence });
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

  /** The button at the top. After coming back, the chat has no card of the order yet. */
  function findOrder() {
    if (order && !items.some((item) => item.kind === "order" && item.order.id === order.id)) add({ kind: "order", order });
  }

  /** Genie does the rest: checks what is possible today, asks before it replaces a cart, and shows a preview. */
  function orderAgain(id: number) {
    closePanel();
    void send(`Order ${id} again`);
  }

  /** The message names the order. A plain "yes" from an old button could answer a newer question. */
  function answerReplace(item: ChatItem & { kind: "replace" }, replace: boolean) {
    remove(item.id);
    void send(replace ? `Replace my cart with order ${item.orderId}` : "Keep my cart");
  }

  async function cancelOrder(id: number) {
    try {
      showOrder(await api.cancelOrder(id));
      say(`Order ${id} is cancelled. Nothing will be delivered.`); // the last words were still "It should reach you in 30 minutes"
    } catch (error) {
      say(explain(error));
    }
  }

  /** Any change of the profile, always by a tap. Returns what went wrong, or null. */
  async function changeUser(action: () => Promise<User & { unsafe_orders?: UnsafeOrder[] }>): Promise<string | null> {
    try {
      const { unsafe_orders = [], ...changed } = await action();
      setBefore(user);
      setUser(changed);
      moveTickets(["open"], "changed");
      if (items.length > 0 && (changed.city !== user.city || changed.diet !== user.diet)) showPlaces();
      const cart = await api.cart(); // times and problems depend on the profile
      setCart(cart);
      askAboutCart.current = cart.problems.length > 0;
      for (const unsafe of unsafe_orders) await warnAboutOrder(unsafe);
      return null;
    } catch (error) {
      return explain(error);
    }
  }

  /** The kitchen may be cooking something that the user has just ruled out. That is urgent. */
  async function warnAboutOrder({ order_id, problem, can_cancel }: UnsafeOrder) {
    if (warned.current.has(problem)) return;
    warned.current.add(problem);
    const what = can_cancel ? "You can still cancel it here." : "The kitchen has started, so it can't be cancelled. Please don't eat that.";
    say(`Careful! Order ${order_id} is on its way, and it no longer fits. ${problem.replaceAll("Not allowed: ", "")} ${what}`);
    add({ kind: "order", order: await api.order(order_id) });
  }

  async function changeAllergen(word: string, avoid: boolean): Promise<string | null> {
    const change = (add: boolean) => changeUser(() => api.changeProfile(add ? { add_allergens: [word] } : { remove_allergens: [word] }));
    const problem = await change(avoid);
    // One tap must be enough to remove an allergy, so a slip of the finger must be easy to see and to repair.
    if (!problem && !avoid) setToast({ id: newId(), text: `${allergenLabel(word)}: no longer avoided`, undo: () => void change(true) });
    return problem;
  }

  /** The restaurants again, at the end of the chat. Only once: they always show the current place and food choice. */
  function showPlaces() {
    setItems((all) => all.filter((item) => item.kind !== "places"));
    add({ kind: "places" });
  }

  function show(panel: Panel) {
    voice.stop(); // the panel would hide that Genie is listening, and the mute button
    askAboutCart.current = false;
    if (panel === "orders") loadOrders().catch(() => {}); // the old list stays
    setPanel(panel);
  }

  /** If a change left the cart unfit, closing the panel leads to the question about it. */
  function closePanel() {
    setPanel(askAboutCart.current ? "unfit" : null);
    askAboutCart.current = false;
  }

  /** The user's answer: take out what does not fit. */
  async function removeUnfit() {
    const { unfit, nothingFits } = cartTrouble(cart);
    await tryChange(async () => {
      let left = cart;
      for (const line of nothingFits ? cart.items : unfit) left = await api.removeDish(line.dish_id);
      return left;
    });
    setPanel(null);
  }

  /** The other answer: the last change was not worth it. */
  async function goBack() {
    if (!before) return;
    const { city, diet, address, latitude, longitude } = before;
    const problem = await changeUser(async () => {
      if (diet !== user.diet) return api.changeProfile({ diet });
      const changed = await api.changeProfile({ city, address });
      return latitude === null || longitude === null ? changed : api.shareLocation({ latitude, longitude });
    });
    if (problem) say(problem);
    closePanel();
  }

  return {
    // null while loading. Never the restaurants of the old city under the name of the new one.
    welcome: welcome?.rules === rules ? welcome : null,
    panel, show, closePanel, before, goBack, removeUnfit, showPlaces, changeAllergen,
    user, items, cart, order, orders, busy, changing, flights, cartPulse, toast, voice, talk,
    send: (text: string, confidence?: number) => void send(text, confidence),
    confirm: () => void send("yes"),
    checkOrder: () => void send("Check my order"),
    addDish, switchKitchen, removeDish, openMenu, findOrder, cancelOrder, orderAgain, answerReplace,
    setQuantity: (dishId: string, quantity: number) => void tryChange(() => api.setQuantity(dishId, quantity)),
    dismiss: remove,
    changeProfile: (change: ProfileChange) => changeUser(() => api.changeProfile(change)),
    shareLocation: (location: Location) => changeUser(() => api.shareLocation(location)),
    removeLocation: () => changeUser(() => api.removeLocation()),
    closeToast: () => setToast(null),
  };
}

export type Genie = ReturnType<typeof useGenie>;
