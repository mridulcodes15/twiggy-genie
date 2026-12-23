/** The three cards of the demo. The server has the same three in app/demo.py and makes the user. */
import type { Diet } from "./types";

type Preset = { id: string; title: string; dish: string; cuisine: string; diet: Diet; allergens: string[]; city: string; budget: number };

export const PRESETS: Preset[] = [
  { id: "veg-mumbai", title: "Veg, no peanuts", dish: "Kadai Paneer", cuisine: "North Indian", diet: "veg", allergens: ["peanut"], city: "Mumbai", budget: 500 },
  { id: "jain-pune", title: "Jain", dish: "Idli Sambar", cuisine: "Breakfast", diet: "jain", allergens: [], city: "Pune", budget: 400 },
  { id: "nonveg-hyderabad", title: "Non-veg", dish: "Butter Chicken", cuisine: "Biryani", diet: "nonveg", allergens: [], city: "Hyderabad", budget: 600 },
];
