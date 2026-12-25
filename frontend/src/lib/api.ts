/** Everything the page can ask for. The real server answers, or the mock if NEXT_PUBLIC_MOCK=1. */
import { mockApi } from "./mock/api";
import { serverApi } from "./server";
import type { Answers, Cart, ChatEvent, Location, Menu, Order, ProfileChange, SearchResponse, Suggestion, UnsafeOrder, User } from "./types";

export interface Api {
  /** Who was signed in when this tab was last open, or null. */
  resume(): Promise<User | null>;
  startDemo(answers: Answers): Promise<User>;
  login(email: string, password: string): Promise<User>;
  /** Is there no account with this email yet? If there is one, it fails with status 409. */
  checkEmail(email: string): Promise<void>;
  signUp(email: string, password: string, answers: Answers): Promise<User>;
  /** Also makes the server forget this conversation. */
  signOut(): void;

  /** Only for taps by the user. It can also loosen the food rules. */
  changeProfile(change: ProfileChange): Promise<User & { unsafe_orders: UnsafeOrder[] }>;
  shareLocation(location: Location): Promise<User>;
  removeLocation(): Promise<User>;

  /** The best match first: well rated and quick. */
  openPlaces(): Promise<SearchResponse>;
  /** Things to tap in the empty chat. Each finds something for this user. */
  suggestions(): Promise<Suggestion[]>;
  menu(restaurantId: string): Promise<Menu>;

  cart(): Promise<Cart>;
  addDish(dishId: string, quantity: number): Promise<Cart>;
  setQuantity(dishId: string, quantity: number): Promise<Cart>;
  removeDish(dishId: string): Promise<Cart>;

  /** The latest ones, the newest first. */
  orders(): Promise<Order[]>;
  order(id: number): Promise<Order>;
  cancelOrder(id: number): Promise<Order>;

  /**
   * Sends a message. `onEvent` is called for each event, one after another.
   * `afterReload`: the first message since the page was loaded again. A yes to the old preview then orders nothing.
   * `confidence` is only for a spoken message: how sure the browser is about the words, from 0 to 1.
   */
  chat(
    message: string, conversationId: string, onEvent: (event: ChatEvent) => Promise<void>, afterReload: boolean, confidence?: number,
  ): Promise<void>;
}

export const api: Api = process.env.NEXT_PUBLIC_MOCK === "1" ? mockApi : serverApi;
