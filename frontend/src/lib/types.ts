/** The shapes of the data. They follow app/schemas.py, so stage 4 can swap the mock for real answers. */

export type Diet = "veg" | "jain" | "eggetarian" | "nonveg";
export type VegType = "veg" | "egg" | "nonveg";

export type Location = { latitude: number; longitude: number };

export type Profile = {
  diet: Diet;
  allergens: string[];
  city: string;
  address: string;
  budget: number;
  location: Location | null; // only if the user tapped "Use my location"
};

export type Restaurant = {
  id: string;
  name: string;
  cuisine: string;
  rating: number;
  travelMinutes: number;
};

export type Dish = {
  id: string;
  restaurantId: string;
  name: string;
  variant: string; // "Large", "Combo"... or empty
  vegType: VegType;
  jain: boolean;
  spice: number; // 0 to 5
  allergens: string[];
  price: number;
  prepMinutes: number;
  rating: number;
};

export type CartLine = { dishId: string; quantity: number };

/** The names of the MCP tools that Genie will call. */
export type ToolName =
  | "search_restaurants"
  | "get_menu"
  | "add_to_cart"
  | "preview_order"
  | "place_order"
  | "cancel_order";

/** One line of the activity list: a tool call, told in plain words. */
export type Step = {
  id: string;
  tool: ToolName;
  doing: string; // "Opening the menu..."
  done: string; // "Opened the menu"
  input: object; // shown under "Details"
  output: object;
  status: "running" | "done" | "refused";
};

export const ORDER_STEPS = ["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"] as const;

export type Order = {
  id: number;
  lines: CartLine[];
  total: number;
  etaMinutes: number;
  step: number; // position in ORDER_STEPS
  cancelled: boolean;
};

/** Everything that can appear in the conversation, from top to bottom. */
export type ChatItem = { id: string } & (
  | { kind: "user"; text: string }
  | { kind: "reply"; text: string } // Genie talking
  | { kind: "activity"; steps: Step[] }
  | { kind: "loading" } // skeleton shapes where dishes are about to appear
  | { kind: "dishes"; dishIds: string[]; restaurantId: string }
  | { kind: "refusal"; dishId: string; reason: string; alternativeId: string | null }
  | { kind: "switch"; dishId: string; quantity: number } // the cart is from another kitchen
  // While "open", the card shows the live cart. Once placed it keeps a copy, because the cart is emptied.
  | { kind: "preview"; status: "open" | "waiting" | "placed" | "old"; placedLines?: CartLine[] }
  | { kind: "bigOrder"; status: "open" | "placed" | "old"; placedLines?: CartLine[] }
  | { kind: "order" }
  | { kind: "error"; retryText: string }
);

/** Like Omit, but it keeps the separate kinds of a union apart. */
export type NewItem = ChatItem extends infer Item ? (Item extends ChatItem ? Omit<Item, "id"> : never) : never;
