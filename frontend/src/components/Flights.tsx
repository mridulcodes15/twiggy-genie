"use client";
/** Dishes on their way into the cart. They fly in a curve: across evenly, but first up and then down. */
import { motion } from "motion/react";
import { findDish, findRestaurant } from "@/lib/mockData";
import type { Flight } from "@/lib/useGenie";
import { DishArt } from "./Art";

const SIZE = 96;

export function Flights({ flights }: { flights: Flight[] }) {
  return flights.map(({ id, dishId, from, to }) => {
    const dish = findDish(dishId);
    // Start and end with the middle of the plate on the middle of each box.
    const start = { x: from.x + Math.min(from.width, 240) / 2 - SIZE / 2, y: from.y + from.height / 2 - SIZE / 2 };
    const end = { x: to.x + to.width / 2 - SIZE / 2, y: to.y + Math.min(to.height / 2, 130) - SIZE / 2 };
    const top = Math.min(start.y, end.y) - 60;
    return (
      <motion.div
        key={id}
        aria-hidden="true"
        style={{
          position: "fixed", zIndex: 20, top: 0, left: 0, width: SIZE, height: SIZE,
          borderRadius: "50%", overflow: "hidden", pointerEvents: "none", boxShadow: "0 14px 30px rgb(43 20 36 / 30%)",
        }}
        initial={{ x: start.x, y: start.y, scale: 0.7 }}
        animate={{ x: end.x, y: [start.y, top, end.y], scale: [0.7, 1.1, 0.55] }}
        transition={{ duration: 0.38, x: { duration: 0.38, ease: "easeIn" }, ease: "easeInOut" }}
      >
        <DishArt name={dish.name} cuisine={findRestaurant(dish.restaurantId).cuisine} />
      </motion.div>
    );
  });
}
