/** The shapes of the server's answers. They follow app/schemas.py and docs/chat-events.md, names included. */

export type Diet = "veg" | "jain" | "eggetarian" | "nonveg";
export type VegType = "veg" | "egg" | "nonveg";
export type Location = { latitude: number; longitude: number };

/** What a user can edit. */
export type Profile = { diet: Diet; allergens: string[]; city: string; address: string; budget: number }; // budget 0: never named one

/** One change by a tap. What is left out stays as it is. */
export type ProfileChange = Partial<Omit<Profile, "allergens">> & { add_allergens?: string[]; remove_allergens?: string[] };

/** The two questions at the start: what do you eat, and where are you? */
export type Answers = { diet: Diet; allergens: string[] } & ({ city: string } | { location: Location });

export type User = Profile & {
  id: number;
  email: string | null;
  latitude: number | null; // only if they tapped "Use my location"
  longitude: number | null;
  is_demo: boolean;
  unknown_allergens: string[]; // our data can't check these, so the server refuses every dish
};

/** An order on its way with a dish that the user has just ruled out. */
export type UnsafeOrder = { order_id: number; problem: string; can_cancel: boolean };

export type Restaurant = { id: string; name: string; city: string; cuisine: string; rating: number; is_open: boolean };

export type MenuDish = {
  id: string;
  name: string;
  veg_type: VegType;
  jain_friendly: boolean;
  spice_level: number; // 0 to 5
  allergens: string[];
  price: number;
  rating: number;
  eta_minutes: number | null;
  allowed: boolean; // decided by the server for this user, and only by the server
  reason: string | null;
};

export type Menu = { restaurant: Restaurant; dishes: MenuDish[] };
export type Suggestion = { text: string; dish: string; cuisine: string };

/** An open restaurant in the list. Price and time are about the dishes that this user can have. */
export type Place = Restaurant & { typical_price: number; eta_minutes: number; dishes: MenuDish[] };

export type SearchResponse = {
  restaurants: Place[];
  note: string | null; // why the list is empty
  refused_dish: MenuDish | null; // the dish exists, but it is not safe for this user
};

export type CartLine = {
  dish_id: string;
  name: string;
  option: string | null; // "₹272, 16 min": the restaurant has more dishes with this name
  veg_type: VegType;
  jain_friendly: boolean;
  allergens: string[];
  spice_level: number;
  rating: number;
  unit_price: number;
  quantity: number;
  line_total: number;
  problem: string | null;
};

export type Cart = {
  restaurant: Restaurant | null; // null when the cart is empty
  items: CartLine[];
  total: number;
  eta_minutes: number | null;
  problems: string[];
};

export type Preview = {
  cart: Cart;
  delivery_city: string;
  delivery_address: string;
  budget_warning: string | null;
  is_second_question: boolean; // the "are you sure?" of a big order
};

export const ORDER_STEPS = ["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"] as const;
export type OrderStep = (typeof ORDER_STEPS)[number];

export type Order = {
  id: number;
  status: OrderStep | "CANCELLED";
  restaurant_name: string;
  items: { dish_id: string; name: string; quantity: number }[];
  total: number;
  minutes_left: number;
  can_cancel: boolean;
  delivery_city: string;
  delivery_address: string; // empty if the profile had none
  placed_at: string; // date and time
};

/** What the chat endpoint sends while Genie works. */
export type ChatEvent =
  | { event: "text"; data: { text: string } }
  | { event: "text_reset"; data: object }
  | { event: "tool_start"; data: { id: number; tool: string; summary: string } }
  | {
      event: "tool_end";
      data: { id: number; tool: string; ok: boolean; summary: string; details: { input: object; output: object } };
    }
  | { event: "cart"; data: Cart }
  | { event: "preview"; data: Preview }
  | { event: "order"; data: Order }
  | { event: "profile"; data: Pick<User, "diet" | "allergens" | "unknown_allergens"> }
  | { event: "past_orders"; data: { orders: Order[] } } // "which one do you mean?"
  | { event: "replace_cart"; data: { order_id: number } } // "your cart is not empty: shall I replace it?"
  | { event: "food_choice"; data: object } // only the user's tap can change it, so show the button
  | { event: "error"; data: { message: string; can_retry: boolean } }
  | { event: "done"; data: { tool_calls: number; input_tokens: number; output_tokens: number } };

/** One line of the activity list: a tool call, told in plain words by the server. */
export type Step = {
  id: string;
  tool: string;
  summary: string;
  status: "running" | "done" | "refused";
  details?: { input: object; output: object };
};

/**
 * open: a yes counts. waiting: a message is on its way. changed: the cart moved on, so it needs a new look.
 * reloaded: it was open when the page was loaded again, so it needs a new look too.
 * held: a big order after the first yes. placed: ordered. old: a newer message closed it.
 */
export type TicketStatus = "open" | "waiting" | "changed" | "reloaded" | "held" | "placed" | "old";

/** Everything that can appear in the conversation, from top to bottom. */
export type ChatItem = { id: string } & (
  | { kind: "user"; text: string }
  | { kind: "reply"; text: string; restored?: boolean } // restored: it was here before a reload, so it does not appear word by word
  | { kind: "activity"; steps: Step[] }
  | { kind: "loading" } // skeleton shapes where dishes are about to appear
  | { kind: "dishes"; place: Restaurant; dishes: MenuDish[] }
  | { kind: "refusal"; dish: MenuDish }
  | { kind: "food" } // the button to change the food choice
  | { kind: "places" } // the restaurants, for the current place and food choice
  | { kind: "switch"; dish: MenuDish; place: Restaurant } // the cart is from another kitchen
  | { kind: "preview"; status: TicketStatus; preview: Preview }
  | { kind: "order"; order: Order }
  | { kind: "past"; orders: Order[] } // to choose one of them
  | { kind: "replace"; orderId: number } // the cart is not empty, and an old order would replace it
  | { kind: "error"; message: string; retryText: string | null; confidence?: number } // confidence: it was spoken
);

/** Like Omit, but it keeps the separate kinds of a union apart. */
export type NewItem = ChatItem extends infer Item ? (Item extends ChatItem ? Omit<Item, "id"> : never) : never;
