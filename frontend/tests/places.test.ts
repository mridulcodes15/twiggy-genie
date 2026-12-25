/** Sorting the restaurants: see src/lib/places.ts. */
import assert from "node:assert/strict";
import { test } from "node:test";
import { sorted } from "../src/lib/places.ts";
import type { Place } from "../src/lib/types.ts";

const place = (id: string, rating: number, eta_minutes: number, typical_price: number) => ({ id, rating, eta_minutes, typical_price }) as Place;
const places = [place("a", 4.5, 30, 300), place("b", 4.9, 50, 200), place("c", 4.0, 20, 300)]; // as the server sent them
const order = (by: Parameters<typeof sorted>[1]) => sorted(places, by).map(({ id }) => id).join("");

test("each way to sort", () => {
  assert.equal(order("match"), "abc");
  assert.equal(order("fastest"), "cab");
  assert.equal(order("rating"), "bac");
  assert.equal(order("price"), "bac"); // a and c cost the same, and a is the better match
});

test("sorting changes nothing in the original list", () => {
  sorted(places, "price");
  assert.equal(order("match"), "abc");
});
