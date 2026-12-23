/** Words and numbers as people read them. Nothing here decides what somebody may eat: the server does. */
import type { Diet } from "./types";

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

/** "Masala Dosa (Large)" is a Masala Dosa, size Large. */
export function splitName(full: string): { name: string; variant: string } {
  const [, name, variant] = full.match(/^(.*?) \((.*)\)$/) ?? [null, full, ""];
  return { name, variant: variant.replace(") (", ", ") }; // "Veg Thali (Coastal) (Large)" has two
}
