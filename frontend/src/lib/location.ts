/**
 * Finding the nearest city from the browser's position. No map service is asked: we only compare distances.
 * This is a copy of app/eta.py for the mock. In stage 4, PUT /api/me/location decides.
 */
import type { Location } from "./types";

const CITY_CENTRES: Record<string, Location> = {
  Bengaluru: { latitude: 12.9716, longitude: 77.5946 },
  Mumbai: { latitude: 19.076, longitude: 72.8777 },
  Delhi: { latitude: 28.6139, longitude: 77.209 },
  Hyderabad: { latitude: 17.385, longitude: 78.4867 },
  Chennai: { latitude: 13.0827, longitude: 80.2707 },
  Pune: { latitude: 18.5204, longitude: 73.8567 },
};
const MAX_CITY_DISTANCE_KM = 25;

export const CITIES = Object.keys(CITY_CENTRES);

/** Straight-line distance over the Earth's surface (the haversine formula). */
function distanceKm(a: Location, b: Location): number {
  const radians = (degrees: number) => (degrees * Math.PI) / 180;
  const north = Math.sin(radians(b.latitude - a.latitude) / 2) ** 2;
  const east = Math.sin(radians(b.longitude - a.longitude) / 2) ** 2;
  const part = north + Math.cos(radians(a.latitude)) * Math.cos(radians(b.latitude)) * east;
  return 2 * 6371 * Math.asin(Math.sqrt(part));
}

/** The closest city we deliver in, or null if even that one is too far away. */
export function nearestCity(place: Location): string | null {
  const distanceTo = (city: string) => distanceKm(place, CITY_CENTRES[city]);
  const closest = CITIES.reduce((best, city) => (distanceTo(city) < distanceTo(best) ? city : best));
  return distanceTo(closest) <= MAX_CITY_DISTANCE_KM ? closest : null;
}

/**
 * Asks the browser, which asks the user. Call this only from a tap, never when a page opens.
 * Answers with a position rounded to about 100 m, or says why there is none.
 */
export function askBrowser(): Promise<Location | "refused" | "failed"> {
  return new Promise((resolve) => {
    if (!navigator.geolocation) return resolve("failed");
    const round = (degrees: number) => Math.round(degrees * 1000) / 1000;
    navigator.geolocation.getCurrentPosition(
      ({ coords }) => resolve({ latitude: round(coords.latitude), longitude: round(coords.longitude) }),
      (error) => resolve(error.code === error.PERMISSION_DENIED ? "refused" : "failed"),
      { timeout: 10_000, maximumAge: 60_000 },
    );
  });
}
