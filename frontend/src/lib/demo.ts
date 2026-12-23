/** The demo. In stage 4 a tap on a card calls POST /api/demo/session, which knows the same three presets. */
import type { Profile } from "./types";

/** Who is using the app. `demo` changes three things only: the note at the top, the profile, and the message limit. */
export type Session = { profile: Profile; demo: boolean };

export const DEMO_MESSAGES = 20;
export const DEMO_LIMIT_REPLY =
  "That's all the messages this demo has. Your cart and your order still work, and with a free account we can keep talking.";

export const PRESETS: { id: string; title: string; dish: string; cuisine: string; profile: Profile }[] = [
  {
    id: "veg-mumbai",
    title: "Veg, no peanuts",
    dish: "Kadai Paneer",
    cuisine: "North Indian",
    profile: { diet: "veg", allergens: ["peanut"], city: "Mumbai", budget: 500, address: "Demo address, Bandra West", location: null },
  },
  {
    id: "jain-pune",
    title: "Jain",
    dish: "Idli Sambar",
    cuisine: "Breakfast",
    profile: { diet: "jain", allergens: [], city: "Pune", budget: 400, address: "Demo address, Kothrud", location: null },
  },
  {
    id: "nonveg-hyderabad",
    title: "Non-veg",
    dish: "Butter Chicken",
    cuisine: "Biryani",
    profile: { diet: "nonveg", allergens: [], city: "Hyderabad", budget: 600, address: "Demo address, Banjara Hills", location: null },
  },
];
