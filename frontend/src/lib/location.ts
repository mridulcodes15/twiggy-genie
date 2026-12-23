import type { Location } from "./types";

/**
 * Asks the browser, which asks the user. Call this only from a tap, never when a page opens.
 * Answers with a position rounded to about 100 m, or says why there is none. The server finds the city.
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
