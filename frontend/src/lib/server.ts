/** The real server. The only file that knows addresses, the token and HTTP. */
import type { Api } from "./api";
import type { ChatEvent, User } from "./types";

const ADDRESS = (process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000").replace(/\/+$/, "");
const NO_CONTACT = "I can't reach the kitchens. Check your internet, then try again.";

/** `status` is the HTTP code, or 0 if no answer came. The message can be shown to the user. */
export class ApiError extends Error {
  constructor(readonly status: number, message: string) {
    super(message);
  }
}

// sessionStorage belongs to one tab and is gone when the tab closes.
const TOKEN = "genie-token";
const token = () => sessionStorage.getItem(TOKEN);

async function send(method: string, path: string, body?: object): Promise<Response> {
  const headers: Record<string, string> = {};
  if (body) headers["Content-Type"] = "application/json";
  if (token()) headers.Authorization = `Bearer ${token()}`;

  let response: Response;
  try {
    response = await fetch(ADDRESS + path, { method, headers, body: body && JSON.stringify(body) });
  } catch {
    throw new ApiError(0, NO_CONTACT);
  }
  if (response.ok) return response;
  const { detail } = await response.json().catch(() => ({ detail: null }));
  // `detail` is a sentence, or for a badly filled form a list with one entry per field.
  const text = typeof detail === "string" ? detail : detail?.[0]?.msg;
  throw new ApiError(response.status, text ?? "Something went wrong on our side. Please try again.");
}

async function call<T>(method: string, path: string, body?: object): Promise<T> {
  return (await send(method, path, body)).json();
}

/** Every way in gives us a token. The profile is a second request. */
async function enter(path: string, body: object): Promise<User> {
  sessionStorage.removeItem(TOKEN); // an old token must not go along
  const answer = await call<{ token: string }>("POST", path, body);
  sessionStorage.setItem(TOKEN, answer.token);
  return call<User>("GET", "/api/me");
}

/** Reads "event: ...\ndata: ...\n\n" blocks. A network piece can end in the middle of one. */
async function readEvents(response: Response, onEvent: (event: ChatEvent) => Promise<void>) {
  const reader = response.body!.pipeThrough(new TextDecoderStream()).getReader();
  let rest = "";
  let done = false; // the server says "done" at the end. Without it, the connection broke.
  try {
    while (true) {
      const piece = await reader.read();
      if (piece.done) break;
      const blocks = (rest + piece.value).split("\n\n");
      rest = blocks.pop()!;
      for (const block of blocks) {
        const [name, data] = block.split("\n");
        const event = { event: name.slice("event: ".length), data: JSON.parse(data.slice("data: ".length)) } as ChatEvent;
        done ||= event.event === "done";
        await onEvent(event);
      }
    }
  } catch {
    throw new ApiError(0, NO_CONTACT);
  }
  if (!done) throw new ApiError(0, NO_CONTACT);
}

const path = (dishId: string) => `/api/cart/items/${encodeURIComponent(dishId)}`;

export const serverApi: Api = {
  async resume() {
    if (!token()) return null;
    try {
      return await call("GET", "/api/me");
    } catch (error) {
      if (error instanceof ApiError && error.status === 401) sessionStorage.removeItem(TOKEN);
      return null;
    }
  },
  startDemo: (preset) => enter("/api/demo/session", { preset }),
  login: (email, password) => enter("/api/login", { email, password }),
  signUp: (email, password, profile) => enter("/api/signup", { email, password, ...profile }),
  signOut: () => sessionStorage.removeItem(TOKEN),

  saveProfile: ({ diet, allergens, city, address, budget }) =>
    call("PUT", "/api/me", { diet, allergens, city, address, budget }),
  shareLocation: (location) => call("PUT", "/api/me/location", location),
  removeLocation: () => call("DELETE", "/api/me/location"),

  openPlaces: () => call("GET", "/api/restaurants"),
  suggestions: () => call("GET", "/api/suggestions"),
  menu: (restaurantId) => call("GET", `/api/restaurants/${encodeURIComponent(restaurantId)}/menu`),

  cart: () => call("GET", "/api/cart"),
  addDish: (dish_id, quantity) => call("POST", "/api/cart/items", { dish_id, quantity }),
  setQuantity: (dishId, quantity) => call("PATCH", path(dishId), { quantity }),
  removeDish: (dishId) => call("DELETE", path(dishId)),

  order: (id) => call("GET", `/api/orders/${id}`),
  cancelOrder: (id) => call("POST", `/api/orders/${id}/cancel`),

  async chat(message, conversation_id, onEvent) {
    await readEvents(await send("POST", "/api/chat", { message, conversation_id }), onEvent);
  },
};
