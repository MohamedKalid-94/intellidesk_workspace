import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  turbopack: {
    // The project root is this folder. Without this, Next.js picks the repo root (it has a package-lock.json too).
    root: process.cwd(),
    // Keeps Tailwind working. This block comes from create-next-app, so do not delete it.
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
};

export default nextConfig;