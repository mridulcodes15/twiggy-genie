import type { NextConfig } from "next";

// Without this, a forgotten setting would give a live page that calls the visitor's own computer.
const { NODE_ENV, NEXT_PUBLIC_API_URL, NEXT_PUBLIC_MOCK } = process.env;
if (NODE_ENV === "production" && !NEXT_PUBLIC_API_URL && NEXT_PUBLIC_MOCK !== "1") {
  throw new Error("Set NEXT_PUBLIC_API_URL to the address of the backend. See .env.example.");
}
// Without https://, the browser would look for the backend inside our own site.
if (NEXT_PUBLIC_API_URL && !/^https?:\/\//.test(NEXT_PUBLIC_API_URL)) {
  throw new Error("NEXT_PUBLIC_API_URL must start with https://");
}

const config: NextConfig = {
  // Tells Next.js that this folder is the whole project, so it does not search the parent folders.
  turbopack: { root: import.meta.dirname },
  devIndicators: false,
};

export default config;
