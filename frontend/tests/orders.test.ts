/** Two orders on the way at once, and coming back to one: see src/lib/orders.ts. */
import assert from "node:assert/strict";
import { test } from "node:test";
import { latest, toFollow } from "../src/lib/orders.ts";
import type { ChatItem, Order } from "../src/lib/types.ts";

const order = (id: number, status: Order["status"] = "PLACED"): Order => ({
  id, status, restaurant_name: "Hut", items: [], total: 300, minutes_left: 20, can_cancel: true, delivery_city: "Pune", delivery_address: "", placed_at: "2026-12-18T14:00:00Z",
});
const card = (o: Order): ChatItem => ({ id: `item-${o.id}`, kind: "order", order: o });

test("both of two running orders are followed", () => {
  assert.deepEqual(toFollow(order(2), [card(order(1)), card(order(2))]), [1, 2]);
});

test("somebody who comes back has no card yet, but the order is followed", () => {
  assert.deepEqual(toFollow(order(5), []), [5]);
});

test("a finished order is not asked about again", () => {
  assert.deepEqual(toFollow(order(3, "DELIVERED"), [card(order(1, "CANCELLED")), card(order(2, "PREPARING"))]), [2]);
  assert.deepEqual(toFollow(null, []), []);
});

test("the bar shows the latest order, also when news about an older one comes later", () => {
  assert.equal(latest(order(2), order(1, "PREPARING")).id, 2);
  assert.equal(latest(order(2), order(2, "PREPARING")).status, "PREPARING");
  assert.equal(latest(null, order(1)).id, 1);
});
