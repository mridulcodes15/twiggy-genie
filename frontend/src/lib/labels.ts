/** Words and numbers as people read them. Nothing here decides what somebody may eat: the server does. */
import type { Diet, MenuDish } from "./types";

// Made once and shared: building a formatter is slow, and a counting total asks for one on every frame.
const indianNumber = new Intl.NumberFormat("en-IN", { maximumFractionDigits: 0 });
export const rupees = (amount: number) => `₹${indianNumber.format(amount)}`;

export const EMPTY_CART = { restaurant: null, items: [], total: 0, eta_minutes: null, problems: [] };

export const CITIES = ["Bengaluru", "Mumbai", "Delhi", "Hyderabad", "Chennai", "Pune"];

/** The boxes to tick in the profile. Any other word can be typed. */
export const ALLERGENS = [
  { label: "Peanuts", tag: "peanut" },
  { label: "Tree nuts", tag: "tree_nut" },
  { label: "Dairy", tag: "dairy" },
  { label: "Gluten", tag: "gluten" },
  { label: "Soy", tag: "soy" },
  { label: "Egg", tag: "egg" },
  { label: "Shellfish", tag: "shellfish" },
  { label: "Fish", tag: "fish" },
];
export const allergenLabel = (tag: string) => ALLERGENS.find((a) => a.tag === tag)?.label ?? tag;

export const DIETS: { value: Diet; label: string; hint: string }[] = [
  { value: "veg", label: "Veg", hint: "No meat, no egg" },
  { value: "jain", label: "Jain", hint: "No onion, garlic, roots" },
  { value: "eggetarian", label: "Egg is fine", hint: "Veg, plus egg" },
  { value: "nonveg", label: "Everything", hint: "Meat and fish too" },
];

export const LONG_WAIT = 60; // minutes. Genie uses the same number: see app/agent.py

/** The same words as Genie uses, for the levels 0 to 5: see app/catalogue.py. */
export const SPICE_WORDS = ["Not spicy", "Mild", "Medium spicy", "Medium spicy", "Spicy", "Very spicy"];

/**
 * Some restaurants have several dishes with the same name, for another price or in another time. Here they become one
 * dish with options, the cheapest first, then the quickest. An option that looks the same as another one is left out.
 */
export function byName(dishes: MenuDish[]): MenuDish[][] {
  const sorted = [...dishes].sort(
    (a, b) => a.name.localeCompare(b.name) || a.price - b.price || (a.eta_minutes ?? 0) - (b.eta_minutes ?? 0) || b.rating - a.rating,
  );
  const groups = new Map<string, MenuDish[]>();
  for (const dish of sorted) {
    const group = groups.get(dish.name) ?? [];
    const same = (other: MenuDish) =>
      other.price === dish.price && other.eta_minutes === dish.eta_minutes && SPICE_WORDS[other.spice_level] === SPICE_WORDS[dish.spice_level];
    if (!group.some(same)) group.push(dish);
    groups.set(dish.name, group);
  }
  return [...groups.values()];
}

/** "Masala Dosa (Large)" is a Masala Dosa, size Large. */
export function splitName(full: string): { name: string; variant: string } {
  const [, name, variant] = full.match(/^(.*?) \((.*)\)$/) ?? [null, full, ""];
  return { name, variant: variant.replace(") (", ", ") }; // "Veg Thali (Coastal) (Large)" has two
}
