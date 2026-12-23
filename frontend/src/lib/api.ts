/** Everything the page can ask for. The real server answers, or the mock if NEXT_PUBLIC_MOCK=1. */
import { mockApi } from "./mock/api";
import { serverApi } from "./server";
import type { Cart, ChatEvent, Location, Menu, Order, Profile, SearchResponse, Suggestion, User } from "./types";

export interface Api {
  /** Who was signed in when this tab was last open, or null. */
  resume(): Promise<User | null>;
  startDemo(preset: string): Promise<User>;
  login(email: string, password: string): Promise<User>;
  signUp(email: string, password: string, profile: Profile): Promise<User>;
  signOut(): void;

  saveProfile(profile: Profile): Promise<User>;
  shareLocation(location: Location): Promise<User>;
  removeLocation(): Promise<User>;

  openPlaces(): Promise<SearchResponse>;
  /** Things to tap in the empty chat. Each finds something for this user. */
  suggestions(): Promise<Suggestion[]>;
  menu(restaurantId: string): Promise<Menu>;

  cart(): Promise<Cart>;
  addDish(dishId: string, quantity: number): Promise<Cart>;
  setQuantity(dishId: string, quantity: number): Promise<Cart>;
  removeDish(dishId: string): Promise<Cart>;

  order(id: number): Promise<Order>;
  cancelOrder(id: number): Promise<Order>;

  /** Sends a message. `onEvent` is called for each event, one after another. */
  chat(message: string, conversationId: string, onEvent: (event: ChatEvent) => Promise<void>): Promise<void>;
}

export const api: Api = process.env.NEXT_PUBLIC_MOCK === "1" ? mockApi : serverApi;
