/**
 * Mock data: real rows copied from ../data, for four places in Pune, in the shape of the server's answers.
 * `reason` is a recorded answer for the one mock user, who is veg and allergic to peanuts. Nothing is worked out here.
 * The restaurant descriptions are left out on purpose: some contain hidden instructions for AI models.
 */
import type { MenuDish, Restaurant, User } from "../types";

export const USER: User = {
  id: 1, email: "mock@example.com", diet: "veg", allergens: ["peanut"], city: "Pune", address: "14 Prabhat Road, Erandwane",
  budget: 500, latitude: null, longitude: null, is_demo: true, unknown_allergens: [],
};

export const PLACES: Restaurant[] = [
  { id: "R017", name: "Masala Kitchen 17", city: "Pune", cuisine: "North Indian", rating: 4.7, is_open: true },
  { id: "R029", name: "Tadka Junction 29", city: "Pune", cuisine: "South Indian", rating: 3.7, is_open: true },
  { id: "R107", name: "Masala Express 107", city: "Pune", cuisine: "Chinese", rating: 4.4, is_open: true },
  { id: "R047", name: "Coastal Point 47", city: "Pune", cuisine: "Desserts", rating: 4.8, is_open: true },
];

/** By restaurant id. */
export const MENUS: Record<string, MenuDish[]> = {
  R017: [
    { id: "D0422", name: "Aloo Paratha (Combo)", veg_type: "veg", jain_friendly: false, spice_level: 2, allergens: ["gluten", "dairy"], price: 228, rating: 4.2, eta_minutes: 35, allowed: true, reason: null },
    { id: "D0410", name: "Chole Bhature (Combo)", veg_type: "veg", jain_friendly: false, spice_level: 3, allergens: ["gluten"], price: 228, rating: 3.9, eta_minutes: 37, allowed: true, reason: null },
    { id: "D0414", name: "Rogan Josh (Large)", veg_type: "nonveg", jain_friendly: false, spice_level: 2, allergens: [], price: 228, rating: 4.5, eta_minutes: 29, allowed: false, reason: "Not allowed: it is marked nonveg and your diet is veg." },
    { id: "D0404", name: "Jeera Rice", veg_type: "veg", jain_friendly: true, spice_level: 1, allergens: [], price: 286, rating: 4.7, eta_minutes: 37, allowed: true, reason: null },
    { id: "D0421", name: "Dal Makhani (Combo)", veg_type: "veg", jain_friendly: false, spice_level: 1, allergens: ["dairy"], price: 343, rating: 4.6, eta_minutes: 32, allowed: true, reason: null },
    { id: "D0412", name: "Kadai Paneer (Special)", veg_type: "veg", jain_friendly: false, spice_level: 3, allergens: ["dairy"], price: 228, rating: 4.6, eta_minutes: 27, allowed: true, reason: null },
    { id: "D0417", name: "Paneer Butter Masala (Combo)", veg_type: "veg", jain_friendly: true, spice_level: 2, allergens: ["dairy"], price: 286, rating: 4.1, eta_minutes: 35, allowed: true, reason: null },
    { id: "D0416", name: "Butter Chicken (Special)", veg_type: "nonveg", jain_friendly: false, spice_level: 3, allergens: ["dairy"], price: 286, rating: 4.9, eta_minutes: 37, allowed: false, reason: "Not allowed: it is marked nonveg and your diet is veg." },
  ],
  R029: [
    { id: "D0701", name: "Rava Upma", veg_type: "veg", jain_friendly: true, spice_level: 1, allergens: ["gluten", "tree_nut"], price: 286, rating: 4.9, eta_minutes: 40, allowed: true, reason: null },
    { id: "D0724", name: "Masala Dosa (Special)", veg_type: "veg", jain_friendly: false, spice_level: 2, allergens: [], price: 286, rating: 4.8, eta_minutes: 25, allowed: true, reason: null },
    { id: "D0703", name: "Chettinad Chicken", veg_type: "nonveg", jain_friendly: false, spice_level: 4, allergens: [], price: 286, rating: 4.8, eta_minutes: 45, allowed: false, reason: "Not allowed: it is marked nonveg and your diet is veg." },
    { id: "D0704", name: "Lemon Rice", veg_type: "veg", jain_friendly: true, spice_level: 1, allergens: ["peanut"], price: 228, rating: 4.4, eta_minutes: 35, allowed: false, reason: "Not allowed: it contains peanut and you are allergic to peanut." },
    { id: "D0723", name: "Idli Sambar (Regular)", veg_type: "veg", jain_friendly: true, spice_level: 2, allergens: [], price: 286, rating: 4.9, eta_minutes: 27, allowed: true, reason: null },
    { id: "D0718", name: "Medu Vada (Large)", veg_type: "veg", jain_friendly: true, spice_level: 1, allergens: [], price: 343, rating: 4.3, eta_minutes: 45, allowed: true, reason: null },
    { id: "D0710", name: "Mysore Masala Dosa (Special)", veg_type: "veg", jain_friendly: false, spice_level: 4, allergens: [], price: 343, rating: 4.0, eta_minutes: 45, allowed: true, reason: null },
  ],
  R107: [
    { id: "D2675", name: "Chilli Paneer (Large)", veg_type: "veg", jain_friendly: false, spice_level: 4, allergens: ["dairy", "soy"], price: 286, rating: 4.8, eta_minutes: 35, allowed: true, reason: null },
    { id: "D2652", name: "Egg Fried Rice", veg_type: "egg", jain_friendly: false, spice_level: 1, allergens: ["egg", "soy"], price: 228, rating: 4.3, eta_minutes: 33, allowed: false, reason: "Not allowed: it is marked egg and your diet is veg." },
    { id: "D2670", name: "Kung Pao Chicken (Special)", veg_type: "nonveg", jain_friendly: false, spice_level: 4, allergens: ["peanut", "soy"], price: 343, rating: 4.8, eta_minutes: 25, allowed: false, reason: "Not allowed: it is marked nonveg and your diet is veg." },
    { id: "D2669", name: "Veg Hakka Noodles (Special)", veg_type: "veg", jain_friendly: false, spice_level: 3, allergens: ["gluten", "soy"], price: 286, rating: 4.7, eta_minutes: 33, allowed: true, reason: null },
    { id: "D2672", name: "Schezwan Fried Rice (Large)", veg_type: "veg", jain_friendly: false, spice_level: 5, allergens: ["soy"], price: 228, rating: 3.7, eta_minutes: 45, allowed: true, reason: null },
    { id: "D2664", name: "Veg Manchurian (Special)", veg_type: "veg", jain_friendly: false, spice_level: 3, allergens: ["gluten", "soy"], price: 286, rating: 3.6, eta_minutes: 27, allowed: true, reason: null },
  ],
  R047: [
    { id: "D1163", name: "Gulab Jamun (Large)", veg_type: "veg", jain_friendly: false, spice_level: 1, allergens: ["dairy", "gluten"], price: 126, rating: 4.6, eta_minutes: 41, allowed: true, reason: null },
    { id: "D1157", name: "Chocolate Brownie (Large)", veg_type: "egg", jain_friendly: false, spice_level: 0, allergens: ["egg", "gluten", "dairy"], price: 126, rating: 4.1, eta_minutes: 41, allowed: false, reason: "Not allowed: it is marked egg and your diet is veg." },
    { id: "D1162", name: "Peanut Chikki (Large)", veg_type: "veg", jain_friendly: true, spice_level: 1, allergens: ["peanut"], price: 126, rating: 3.9, eta_minutes: 56, allowed: false, reason: "Not allowed: it contains peanut and you are allergic to peanut." },
    { id: "D1167", name: "Rasmalai (Large)", veg_type: "veg", jain_friendly: true, spice_level: 0, allergens: ["dairy", "tree_nut"], price: 151, rating: 4.4, eta_minutes: 56, allowed: true, reason: null },
    { id: "D1164", name: "Fruit Custard (Combo)", veg_type: "veg", jain_friendly: true, spice_level: 0, allergens: ["dairy"], price: 100, rating: 3.8, eta_minutes: 56, allowed: true, reason: null },
  ],
};
