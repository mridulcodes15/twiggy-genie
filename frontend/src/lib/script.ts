/**
 * The stand-in for the AI model: it looks for a few words and picks a ready-made plan.
 * Stage 4 replaces this file with a real model that chooses the tools itself.
 */

export const SUGGESTIONS = [
  { text: "Something spicy under ₹300, no peanuts", dish: "Kadai Paneer" },
  { text: "Veg dinner for two", dish: "Paneer Butter Masala" },
  { text: "Lemon rice, please", dish: "Lemon Rice" },
  { text: "Chole bhature for 10 at the office", dish: "Chole Bhature" },
];

/** What the user wants, as far as our simple word search can tell. */
export type Intent =
  | { type: "order"; dishId: string; quantity: number; search: object; reply: string }
  | { type: "browse"; restaurantId: string; dishIds?: string[]; reply: string }
  | { type: "yes" | "change" | "track" | "cancel" | "double" | "error" | "unknown" };

/** The first pattern that matches wins, so the more special ones come first. */
const PATTERNS: [RegExp, Intent][] = [
  // Only a plain yes orders food. "Yes, but make it two" must not, so nothing may follow except "please".
  [/^(yes|yep|yeah|haan|go ahead|place (it|the order))[,\s]*(please)?[.!\s]*$/i, { type: "yes" }],
  [/^(no|not yet|wait|change something)[.!\s]*$/i, { type: "change" }],
  [/cancel/i, { type: "cancel" }],
  [/track|where.*(order|food)/i, { type: "track" }],
  [/make it (two|2)|double/i, { type: "double" }],
  [/show.*error/i, { type: "error" }],
  [
    /spicy/i,
    {
      type: "order",
      dishId: "D0412",
      quantity: 1,
      search: { max_price: 300, veg: true },
      reply: "Kadai Paneer it is. Proper heat, a big hit at Masala Kitchen, and no peanuts anywhere in it.",
    },
  ],
  [
    /lemon rice/i,
    { type: "order", dishId: "D0704", quantity: 1, search: { dish: "lemon rice" }, reply: "One Lemon Rice, coming up." },
  ],
  [
    /office|chole|for (10|ten)/i,
    {
      type: "order",
      dishId: "D0410",
      quantity: 10,
      search: { dish: "chole bhature" },
      reply: "Ten plates of Chole Bhature for the team. They'll all arrive together.",
    },
  ],
  [
    /dinner|for two|paneer/i,
    {
      type: "browse",
      restaurantId: "R017",
      dishIds: ["D0417", "D0421", "D0422", "D0404"],
      reply: "For two, I'd share a paneer and a dal, with rice or parathas. Tap what you fancy.",
    },
  ],
  [/masala kitchen|north indian/i, { type: "browse", restaurantId: "R017", reply: "Here's what's cooking at Masala Kitchen." }],
  [/tadka|dosa|idli|south indian/i, { type: "browse", restaurantId: "R029", reply: "Fresh off the tawa at Tadka Junction." }],
  [/masala express|chinese|noodles/i, { type: "browse", restaurantId: "R107", reply: "Wok's hot at Masala Express." }],
  [/coastal|dessert|sweet|jamun/i, { type: "browse", restaurantId: "R047", reply: "Something sweet from Coastal Point." }],
];

export function understand(text: string): Intent {
  const match = PATTERNS.find(([pattern]) => pattern.test(text.trim()));
  return match ? match[1] : { type: "unknown" };
}
