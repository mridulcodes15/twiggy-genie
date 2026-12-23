/**
 * May this user eat this dish? A small copy of app/rules.py, only so that the mock behaves like the server.
 * In stage 4 the server decides, and this file goes away. A browser must never be the one that decides.
 */
import type { Dish, Profile } from "./types";

/** What people can pick, and the tag that the dataset uses. Fish has no tag: the server looks at the dish name. */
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

export const DIETS: { value: Profile["diet"]; label: string; hint: string }[] = [
  { value: "veg", label: "Veg", hint: "No meat, no egg" },
  { value: "jain", label: "Jain", hint: "No onion, garlic, roots" },
  { value: "eggetarian", label: "Egg is fine", hint: "Veg, plus egg" },
  { value: "nonveg", label: "Everything", hint: "Meat and fish too" },
];

export const allergenLabel = (tag: string) => ALLERGENS.find((a) => a.tag === tag)?.label ?? tag;

/** Allergens somebody typed that our data says nothing about, such as sesame. */
export const unknownAllergens = (profile: Profile) =>
  profile.allergens.filter((tag) => !ALLERGENS.some((a) => a.tag === tag));

/** Returns the reason why the dish is not allowed, or null if it is fine. */
export function whyNot(dish: Dish, profile: Profile): string | null {
  const unknown = unknownAllergens(profile);
  if (unknown.length > 0) return `We can't check dishes for ${unknown.join(", ")}`;

  const allergen = dish.allergens.find((tag) => profile.allergens.includes(tag));
  if (allergen) return `Contains ${allergenLabel(allergen).toLowerCase()}`;

  if (profile.diet === "jain" && !(dish.vegType === "veg" && dish.jain)) return "Not Jain";
  if (profile.diet === "veg" && dish.vegType !== "veg") return dish.vegType === "egg" ? "Has egg" : "Not veg";
  if (profile.diet === "eggetarian" && dish.vegType === "nonveg") return "Has meat";
  return null;
}
