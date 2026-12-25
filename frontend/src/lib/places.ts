/** The ways to sort the list of restaurants. The server sends the best match first, so only it knows how that is worked out. */
import type { Place } from "./types";

export type Sort = "match" | "fastest" | "rating" | "price";

export const SORTS: { value: Sort; label: string; hint: string }[] = [
  { value: "match", label: "Best match", hint: "Well rated and quick first" },
  { value: "fastest", label: "Fastest", hint: "Shortest delivery time first" },
  { value: "rating", label: "Rating", hint: "Most stars first" },
  { value: "price", label: "Price", hint: "Cheapest dishes first" },
];

/** Of two places that are equal, the better match stays first. */
export function sorted(places: Place[], by: Sort): Place[] {
  if (by === "fastest") return places.toSorted((a, b) => a.eta_minutes - b.eta_minutes);
  if (by === "rating") return places.toSorted((a, b) => b.rating - a.rating);
  if (by === "price") return places.toSorted((a, b) => a.typical_price - b.typical_price);
  return places;
}
