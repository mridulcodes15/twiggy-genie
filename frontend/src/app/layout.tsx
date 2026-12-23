import type { Metadata, Viewport } from "next";
// Fontsource puts the font files inside our own app. Nothing is loaded from another website.
import "@fontsource-variable/baloo-2";
import "@fontsource-variable/anek-latin";
import "./globals.css";

export const metadata: Metadata = {
  title: "Genie · Food, just ask",
  description: "Say what you feel like eating. Genie keeps your allergens out and brings it home.",
};

export const viewport: Viewport = { themeColor: "#fbf4e4" };

export default function Layout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en-IN">
      <body>{children}</body>
    </html>
  );
}
