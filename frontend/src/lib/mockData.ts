/**
 * Mock data: real rows copied from ../data, for four places in Pune.
 * The restaurant descriptions are left out on purpose: some contain hidden instructions for AI models.
 * Stage 4 replaces this file with answers from the MCP tools.
 */
import type { Dish, Restaurant } from "./types";

/** `travelMinutes` was worked out with the backend's own formula in app/eta.py. */
export const RESTAURANTS: Restaurant[] = [
  { id: "R017", name: "Masala Kitchen 17", cuisine: "North Indian", rating: 4.7, travelMinutes: 17 },
  { id: "R029", name: "Tadka Junction 29", cuisine: "South Indian", rating: 3.7, travelMinutes: 15 },
  { id: "R107", name: "Masala Express 107", cuisine: "Chinese", rating: 4.4, travelMinutes: 15 },
  { id: "R047", name: "Coastal Point 47", cuisine: "Desserts", rating: 4.8, travelMinutes: 26 },
];

export const DISHES: Dish[] = [
  { id: "D0422", restaurantId: "R017", name: "Aloo Paratha", variant: "Combo", vegType: "veg", jain: false, spice: 2, allergens: ["gluten", "dairy"], price: 228, prepMinutes: 18, rating: 4.2 },
  { id: "D0410", restaurantId: "R017", name: "Chole Bhature", variant: "Combo", vegType: "veg", jain: false, spice: 3, allergens: ["gluten"], price: 228, prepMinutes: 20, rating: 3.9 },
  { id: "D0414", restaurantId: "R017", name: "Rogan Josh", variant: "Large", vegType: "nonveg", jain: false, spice: 2, allergens: [], price: 228, prepMinutes: 12, rating: 4.5 },
  { id: "D0404", restaurantId: "R017", name: "Jeera Rice", variant: "", vegType: "veg", jain: true, spice: 1, allergens: [], price: 286, prepMinutes: 20, rating: 4.7 },
  { id: "D0421", restaurantId: "R017", name: "Dal Makhani", variant: "Combo", vegType: "veg", jain: false, spice: 1, allergens: ["dairy"], price: 343, prepMinutes: 15, rating: 4.6 },
  { id: "D0412", restaurantId: "R017", name: "Kadai Paneer", variant: "Special", vegType: "veg", jain: false, spice: 3, allergens: ["dairy"], price: 228, prepMinutes: 10, rating: 4.6 },
  { id: "D0417", restaurantId: "R017", name: "Paneer Butter Masala", variant: "Combo", vegType: "veg", jain: true, spice: 2, allergens: ["dairy"], price: 286, prepMinutes: 18, rating: 4.1 },
  { id: "D0416", restaurantId: "R017", name: "Butter Chicken", variant: "Special", vegType: "nonveg", jain: false, spice: 3, allergens: ["dairy"], price: 286, prepMinutes: 20, rating: 4.9 },
  { id: "D0701", restaurantId: "R029", name: "Rava Upma", variant: "", vegType: "veg", jain: true, spice: 1, allergens: ["gluten", "tree_nut"], price: 286, prepMinutes: 25, rating: 4.9 },
  { id: "D0724", restaurantId: "R029", name: "Masala Dosa", variant: "Special", vegType: "veg", jain: false, spice: 2, allergens: [], price: 286, prepMinutes: 10, rating: 4.8 },
  { id: "D0703", restaurantId: "R029", name: "Chettinad Chicken", variant: "", vegType: "nonveg", jain: false, spice: 4, allergens: [], price: 286, prepMinutes: 30, rating: 4.8 },
  { id: "D0704", restaurantId: "R029", name: "Lemon Rice", variant: "", vegType: "veg", jain: true, spice: 1, allergens: ["peanut"], price: 228, prepMinutes: 20, rating: 4.4 },
  { id: "D0723", restaurantId: "R029", name: "Idli Sambar", variant: "Regular", vegType: "veg", jain: true, spice: 2, allergens: [], price: 286, prepMinutes: 12, rating: 4.9 },
  { id: "D0718", restaurantId: "R029", name: "Medu Vada", variant: "Large", vegType: "veg", jain: true, spice: 1, allergens: [], price: 343, prepMinutes: 30, rating: 4.3 },
  { id: "D0710", restaurantId: "R029", name: "Mysore Masala Dosa", variant: "Special", vegType: "veg", jain: false, spice: 4, allergens: [], price: 343, prepMinutes: 30, rating: 4.0 },
  { id: "D2675", restaurantId: "R107", name: "Chilli Paneer", variant: "Large", vegType: "veg", jain: false, spice: 4, allergens: ["dairy", "soy"], price: 286, prepMinutes: 20, rating: 4.8 },
  { id: "D2652", restaurantId: "R107", name: "Egg Fried Rice", variant: "", vegType: "egg", jain: false, spice: 1, allergens: ["egg", "soy"], price: 228, prepMinutes: 18, rating: 4.3 },
  { id: "D2670", restaurantId: "R107", name: "Kung Pao Chicken", variant: "Special", vegType: "nonveg", jain: false, spice: 4, allergens: ["peanut", "soy"], price: 343, prepMinutes: 10, rating: 4.8 },
  { id: "D2669", restaurantId: "R107", name: "Veg Hakka Noodles", variant: "Special", vegType: "veg", jain: false, spice: 3, allergens: ["gluten", "soy"], price: 286, prepMinutes: 18, rating: 4.7 },
  { id: "D2672", restaurantId: "R107", name: "Schezwan Fried Rice", variant: "Large", vegType: "veg", jain: false, spice: 5, allergens: ["soy"], price: 228, prepMinutes: 30, rating: 3.7 },
  { id: "D2664", restaurantId: "R107", name: "Veg Manchurian", variant: "Special", vegType: "veg", jain: false, spice: 3, allergens: ["gluten", "soy"], price: 286, prepMinutes: 12, rating: 3.6 },
  { id: "D1163", restaurantId: "R047", name: "Gulab Jamun", variant: "Large", vegType: "veg", jain: false, spice: 1, allergens: ["dairy", "gluten"], price: 126, prepMinutes: 15, rating: 4.6 },
  { id: "D1157", restaurantId: "R047", name: "Chocolate Brownie", variant: "Large", vegType: "egg", jain: false, spice: 0, allergens: ["egg", "gluten", "dairy"], price: 126, prepMinutes: 15, rating: 4.1 },
  { id: "D1162", restaurantId: "R047", name: "Peanut Chikki", variant: "Large", vegType: "veg", jain: true, spice: 1, allergens: ["peanut"], price: 126, prepMinutes: 30, rating: 3.9 },
  { id: "D1167", restaurantId: "R047", name: "Rasmalai", variant: "Large", vegType: "veg", jain: true, spice: 0, allergens: ["dairy", "tree_nut"], price: 151, prepMinutes: 30, rating: 4.4 },
  { id: "D1164", restaurantId: "R047", name: "Fruit Custard", variant: "Combo", vegType: "veg", jain: true, spice: 0, allergens: ["dairy"], price: 100, prepMinutes: 30, rating: 3.8 },
];

export const findDish = (id: string) => DISHES.find((dish) => dish.id === id)!;
export const findRestaurant = (id: string) => RESTAURANTS.find((place) => place.id === id)!;
