/**
 * Keeps the chat over a reload. It is saved where the login is too: in this tab only, and gone when the tab closes or the
 * user signs out. It holds what was on the screen. What Genie remembers is on the server, under the same conversation id.
 */
import type { ChatItem, Step } from "./types";

const KEY = "genie-chat-1"; // a new number if ChatItem changes, so that a new page never reads an old shape
const KEPT = 60; // items. A browser gives a page about 5 MB.
const CUT_SHORT = "The page was loaded again while I was answering. Your cart and your orders are up to date. If something is missing, just ask again.";

type Chat = { userId: number; conversationId: string; items: ChatItem[]; busy: boolean };

/** `busy`: an answer is arriving right now. */
export function saveChat(chat: Chat) {
  const items = chat.items.slice(-KEPT).map(withoutDetails);
  try {
    sessionStorage.setItem(KEY, JSON.stringify({ ...chat, items }));
  } catch {
    forgetChat(); // no room. Better no chat than an old one.
  }
}

/** Null for anybody but the user who wrote it. */
export function loadChat(userId: number): { conversationId: string; items: ChatItem[] } | null {
  const chat = read();
  if (chat?.userId !== userId) return null;
  return { conversationId: chat.conversationId, items: afterReload(chat.items, chat.busy) };
}

export const savedConversation = (): string | null => read()?.conversationId ?? null;
export const forgetChat = () => sessionStorage.removeItem(KEY);

function read(): Chat | null {
  return JSON.parse(sessionStorage.getItem(KEY) ?? "null");
}

/** The raw answers of the tools are by far the biggest part, and nobody opens them again. */
function withoutDetails(item: ChatItem): ChatItem {
  if (item.kind !== "activity") return item;
  return { ...item, steps: item.steps.map(({ details: _, ...step }): Step => step) };
}

/** What was moving stands still now, and an open preview can't be ordered any more without a new look. */
export function afterReload(items: ChatItem[], busy: boolean): ChatItem[] {
  const kept = items.flatMap((item): ChatItem[] => {
    if (item.kind === "loading") return [];
    if (item.kind === "activity") {
      const steps = item.steps.filter((step) => step.status !== "running");
      return steps.length ? [{ ...item, steps }] : [];
    }
    if (item.kind === "reply") return [{ ...item, restored: true }];
    if (item.kind !== "preview") return [item];
    if (item.status === "waiting") return []; // its yes was on the way. The orders say what came of it.
    if (item.status === "held") return [{ ...item, status: "old" }];
    return [["open", "changed"].includes(item.status) ? { ...item, status: "reloaded" } : item];
  });
  return busy ? [...kept, { id: `cut-short-${crypto.randomUUID()}`, kind: "reply", text: CUT_SHORT }] : kept;
}
