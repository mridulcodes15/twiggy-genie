import type { NextConfig } from "next";

const config: NextConfig = {
  // Tells Next.js that this folder is the whole project, so it does not search the parent folders.
  turbopack: { root: import.meta.dirname },
  devIndicators: false,
};

export default config;
