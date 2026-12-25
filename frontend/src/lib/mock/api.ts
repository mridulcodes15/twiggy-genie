/**
 * The mock: the whole app without a server, for working on the design. Switch it on with NEXT_PUBLIC_MOCK=1.
 * It plays the server for one fixed user. Every way in leads to that user, and nothing is checked.
 */
import type { Api } from "../api";
import { EMPTY_CART } from "../labels";
import { ApiError } from "../server";
import { ORDER_STEPS, type Answers, type Cart, type ChatEvent, type MenuDish, type Order, type Restaurant, type User } from "../types";
import { MENUS, PLACES, USER } from "./data";

const ORDER_STEP_MS = 4000;
const BIG_ORDER = 2000;

const wait = (ms: number) => new Promise((resolve) => setTimeout(resolve, ms));

let user: User = USER;
let cart: Cart = EMPTY_CART;
let order: (Order & { placedAt: number }) | null = null;
let preview: "none" | "first" | "second" = "none"; // which question is open

const placeOf = (dishId: string) => PLACES.find((place) => MENUS[place.id].some((dish) => dish.id === dishId))!;
const findDish = (dishId: string) => MENUS[placeOf(dishId).id].find((dish) => dish.id === dishId)!;

function setCart(place: Restaurant, quantities: [string, number][]): Cart {
  const wanted = quantities.filter(([, quantity]) => quantity > 0);
  if (wanted.length === 0) return (cart = EMPTY_CART);
  const items = wanted.map(([id, quantity]) => {
    const dish = findDish(id);
    return { ...dish, dish_id: id, unit_price: dish.price, quantity, option: null, line_total: dish.price * quantity, problem: null };
  });
  return (cart = {
    restaurant: place, items, problems: [],
    total: items.reduce((sum, item) => sum + item.line_total, 0),
    eta_minutes: Math.max(...items.map((item) => findDish(item.dish_id).eta_minutes!)),
  });
}

function change(dishId: string, quantity: (now: number) => number): Cart {
  const place = placeOf(dishId);
  if (cart.restaurant && cart.restaurant.id !== place.id) throw new ApiError(409, `Your cart has dishes from ${cart.restaurant.name}.`);
  const now = new Map(cart.items.map((item) => [item.dish_id, item.quantity]));
  now.set(dishId, quantity(now.get(dishId) ?? 0));
  return setCart(place, [...now]);
}

function orderNow(): Order {
  if (!order) throw new ApiError(404, "There's no order on the way yet. Shall we fix that?");
  if (order.status === "CANCELLED") return order;
  const step = Math.min(Math.floor((Date.now() - order.placedAt) / ORDER_STEP_MS), ORDER_STEPS.length - 1);
  const left = Math.round((cart.eta_minutes ?? 30) * (1 - step / (ORDER_STEPS.length - 1)));
  return { ...order, status: ORDER_STEPS[step], minutes_left: left, can_cancel: step <= 1 };
}

// ---------- The chat: a few words lead to a ready-made answer ----------

type Emit = (event: ChatEvent) => Promise<void>;

async function answer(message: string, emit: Emit) {
  let steps = 0;
  const say = (text: string) => emit({ event: "text", data: { text } });
  async function tool(tool: string, doing: string, summary: string, input: object, output: object, ok = true) {
    const id = ++steps;
    await emit({ event: "tool_start", data: { id, tool, summary: doing } });
    await wait(600);
    await emit({ event: "tool_end", data: { id, tool, ok, summary, details: { input, output } } });
  }
  /** The order in one sentence, as the real server writes it. */
  const inWords = () => {
    const dishes = cart.items.map((item) => `${item.quantity} x ${item.name}`).join(", ");
    return `${dishes} from ${cart.restaurant!.name}: ₹${cart.total}, in about ${cart.eta_minutes} minutes.`;
  };
  async function ask() {
    preview = "first";
    await tool("preview_order", "Working out the total", "Previewed your order", {}, { total: cart.total });
    await showPreview(false);
    await say(`${inWords()} Shall I place this order? Say yes and it's on its way.`);
  }
  const showPreview = (is_second_question: boolean) =>
    emit({
      event: "preview",
      data: {
        cart, is_second_question, delivery_city: user.city, delivery_address: user.address,
        budget_warning: user.budget && cart.total > user.budget ? `This costs ₹${cart.total}, above your usual budget of ₹${user.budget}.` : null,
      },
    });
  async function pick(dishId: string, quantity: number) {
    await tool("search_restaurants", "Checking open places", "Found 4 open places", {}, { restaurants: [] });
    setCart(placeOf(dishId), [[dishId, quantity]]);
    await tool("add_to_cart", "Adding to your cart", `Added ${findDish(dishId).name} to your cart`, { dish_id: dishId, quantity }, cart);
    await emit({ event: "cart", data: cart });
    await ask();
  }

  const question = preview;
  preview = "none"; // any message closes the open question
  await wait(300);

  if (/^(yes|yep|yeah|haan|go ahead)( please)?[.!\s]*$/i.test(message) && question !== "none" && cart.restaurant) {
    if (question === "first" && cart.total > BIG_ORDER) {
      await tool("place_order", "Sending your order", "Held back a big order until your second yes", {}, { placed: false });
      preview = "second";
      await showPreview(true);
      return say(`That's a big one. Nothing is ordered yet. ${inWords()} Are you sure? Say yes once more.`);
    }
    const { restaurant, total } = cart;
    order = { id: 1024, status: "PLACED", restaurant_name: restaurant.name, items: cart.items, total, minutes_left: cart.eta_minutes!, can_cancel: true, delivery_city: user.city, delivery_address: user.address, placed_at: new Date().toISOString(), placedAt: Date.now() };
    await tool("place_order", "Sending your order", "Placed order 1024", {}, { placed: true });
    await emit({ event: "order", data: orderNow() });
    cart = EMPTY_CART;
    await emit({ event: "cart", data: cart });
    return say(`Done! ${restaurant.name} has your order.`);
  }
  if (/check my order/i.test(message) && cart.restaurant) return ask();
  if (/track|where/i.test(message)) {
    if (!order) return say("There's no order on the way yet. Shall we fix that?");
    await tool("track_order", "Checking your order", "Checked order 1024", {}, {});
    return emit({ event: "order", data: orderNow() });
  }
  if (/lemon rice/i.test(message)) {
    const refused_dish: MenuDish = findDish("D0704");
    await tool("search_restaurants", "Checking open places", `Searched for dishes: ${refused_dish.name}: ${refused_dish.reason}`, { dish: "lemon rice" }, { restaurants: [], refused_dish });
    return say("Lemon Rice has peanuts, so not for you. Would Idli Sambar do instead?");
  }
  if (/error/i.test(message)) return emit({ event: "error", data: { message: "I'm a bit swamped right now, sorry. Your cart is safe.", can_retry: true } });
  if (/make it two/i.test(message) && cart.restaurant) {
    await emit({ event: "cart", data: setCart(cart.restaurant, cart.items.map((item) => [item.dish_id, 2])) });
    return ask();
  }
  if (/spicy|mild/i.test(message)) return pick("D0412", 1);
  if (/office|paneer/i.test(message)) return pick("D0410", 10);
  await say("I didn't quite get that. Name a dish or a mood, like “something spicy”.");
}

const start = ({ diet, allergens, ...place }: Answers): User =>
  (user = { ...USER, diet, allergens, city: "city" in place ? place.city : "Pune", address: "" });

export const mockApi: Api = {
  resume: async () => null,
  startDemo: async (answers) => start(answers),
  login: async () => user,
  checkEmail: async () => {},
  signUp: async (_email, _password, answers) => start(answers),
  signOut() {
    user = USER;
    cart = EMPTY_CART;
    order = null;
    preview = "none";
  },
  async changeProfile({ add_allergens = [], remove_allergens = [], ...change }) {
    const allergens = user.allergens.filter((word) => !remove_allergens.includes(word));
    user = { ...user, ...change, allergens: [...allergens, ...add_allergens] };
    return { ...user, unsafe_orders: [] };
  },
  shareLocation: async (location) => (user = { ...user, ...location }),
  removeLocation: async () => (user = { ...user, latitude: null, longitude: null }),

  openPlaces: async () => ({
    restaurants: PLACES.map((place) => ({ ...place, city: user.city, eta_minutes: 30, typical_price: 286, dishes: MENUS[place.id].filter((dish) => dish.allowed) })),
    note: null,
    refused_dish: null,
  }),
  suggestions: async () => [
    { text: "Something spicy under ₹400", dish: "Kadai Paneer", cuisine: "North Indian" },
    { text: "Something mild for two", dish: "Idli Sambar", cuisine: "Breakfast" },
    { text: "Paneer for 10 at the office", dish: "Paneer Butter Masala", cuisine: "Biryani" },
  ],
  async menu(restaurantId) {
    await wait(500);
    return { restaurant: { ...PLACES.find((place) => place.id === restaurantId)!, city: user.city }, dishes: MENUS[restaurantId] };
  },

  cart: async () => cart,
  addDish: async (dishId, quantity) => change(dishId, (now) => now + quantity),
  setQuantity: async (dishId, quantity) => change(dishId, () => quantity),
  removeDish: async (dishId) => change(dishId, () => 0),

  orders: async () => (order ? [orderNow()] : []),
  order: async () => orderNow(),
  async cancelOrder() {
    order = { ...orderNow(), status: "CANCELLED", can_cancel: false, placedAt: 0 };
    return order;
  },

  async chat(message, _conversationId, onEvent) {
    await answer(message, onEvent);
    await onEvent({ event: "done", data: { tool_calls: 0, input_tokens: 0, output_tokens: 0 } });
  },
};
