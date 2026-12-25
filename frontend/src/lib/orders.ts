/** Which orders the page follows. Somebody can have two dinners on the way, and both cards must stay true. */
import type { ChatItem, Order } from "./types";

export const isMoving = (order: Order) => order.status !== "DELIVERED" && order.status !== "CANCELLED";

/** The order for the bar at the top: the latest one. News about an older order must not push it away. */
export const latest = (current: Order | null, news: Order) => (current && current.id > news.id ? current : news);

/** The list with one order in its newest state. An order that is not in it yet is the newest. */
export const withNews = (all: Order[], news: Order) =>
  all.some(({ id }) => id === news.id) ? all.map((order) => (order.id === news.id ? news : order)) : [news, ...all];

/** The ids of all orders on the screen that can still change. */
export function toFollow(order: Order | null, items: ChatItem[]): number[] {
  const shown = items.flatMap((item) => (item.kind === "order" ? [item.order] : []));
  const moving = [...(order ? [order] : []), ...shown].filter(isMoving);
  return [...new Set(moving.map(({ id }) => id))].sort((a, b) => a - b);
}
