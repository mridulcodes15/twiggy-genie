/** The chat after a reload: see src/lib/memory.ts. */
import assert from "node:assert/strict";
import { beforeEach, test } from "node:test";
import { afterReload, forgetChat, loadChat, savedConversation, saveChat } from "../src/lib/memory.ts";
import type { ChatItem, Preview, TicketStatus } from "../src/lib/types.ts";

const store = new Map<string, string>();
let full = false;
globalThis.sessionStorage = {
  getItem: (key: string) => store.get(key) ?? null,
  removeItem: (key: string) => void store.delete(key),
  setItem(key: string, value: string) {
    if (full) throw new Error("QuotaExceededError");
    store.set(key, value);
  },
} as Storage;
beforeEach(() => {
  store.clear();
  full = false;
});

const words: ChatItem = { id: "1", kind: "reply", text: "Hello" };
const ticket = (status: TicketStatus): ChatItem => ({ id: status, kind: "preview", status, preview: {} as Preview });
const statusOf = (items: ChatItem[]) => items.map((item) => (item.kind === "preview" ? item.status : item.kind));

test("the chat and its conversation come back, for the same user only", () => {
  saveChat({ userId: 7, conversationId: "abc", items: [words], busy: false });
  assert.deepEqual(loadChat(7), { conversationId: "abc", items: [{ ...words, restored: true }] });
  assert.equal(loadChat(8), null);
});

test("after signing out nothing is left", () => {
  saveChat({ userId: 7, conversationId: "abc", items: [words], busy: false });
  assert.equal(savedConversation(), "abc");
  forgetChat();
  assert.equal(store.size, 0);
  assert.equal(loadChat(7), null);
});

test("no ticket has a button that orders after a reload", () => {
  const all = (["open", "changed", "held", "placed", "old", "reloaded"] as const).map(ticket);
  assert.deepEqual(statusOf(afterReload(all, false)), ["reloaded", "reloaded", "old", "placed", "old", "reloaded"]);
});

test("a reload in the middle of an answer claims nothing about the order", () => {
  const items = afterReload([ticket("waiting"), { id: "2", kind: "loading" }], true);
  assert.deepEqual(statusOf(items), ["reply"]); // the words say that the orders are up to date
});

test("steps that were running are gone, and the raw answers of the tools are not saved", () => {
  const step = { id: "a", tool: "get_menu", summary: "Read the menu", details: { input: {}, output: { big: "x".repeat(9000) } } };
  const items: ChatItem[] = [{ id: "3", kind: "activity", steps: [{ ...step, status: "done" }, { ...step, id: "b", status: "running" }] }];
  saveChat({ userId: 7, conversationId: "abc", items, busy: true });
  assert.ok([...store.values()][0].length < 500);
  const [activity] = loadChat(7)!.items;
  assert.equal(activity.kind === "activity" && activity.steps.length, 1);
});

test("a full storage loses the chat, but not the page", () => {
  saveChat({ userId: 7, conversationId: "abc", items: [words], busy: false });
  full = true;
  saveChat({ userId: 7, conversationId: "abc", items: [words, words], busy: false });
  assert.equal(loadChat(7), null);
});
