/** Small calculations about a cart. In stage 4 the server sends these numbers. */
import { findDish, findRestaurant } from "./mockData";
import type { CartLine } from "./types";

export const HIGH_VALUE = 2000; // orders above this need a second yes

// Made once and shared: building a formatter is slow, and a counting total asks for one on every frame.
const indianNumber = new Intl.NumberFormat("en-IN", { maximumFractionDigits: 0 });
export const rupees = (amount: number) => `₹${indianNumber.format(amount)}`;

export const cartTotal = (lines: CartLine[]) =>
  lines.reduce((sum, line) => sum + findDish(line.dishId).price * line.quantity, 0);

export const cartCount = (lines: CartLine[]) => lines.reduce((sum, line) => sum + line.quantity, 0);

/** The kitchen cooks everything at once, so the slowest dish decides. Then comes the ride. */
export function cartEta(lines: CartLine[]): number {
  if (lines.length === 0) return 0;
  const dishes = lines.map((line) => findDish(line.dishId));
  return Math.max(...dishes.map((dish) => dish.prepMinutes)) + findRestaurant(dishes[0].restaurantId).travelMinutes;
}
