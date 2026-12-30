import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";

const apiOrigin = process.env.VELORA_FRONTEND_API_ORIGIN ?? "http://127.0.0.1:8000";
const origin = new URL(apiOrigin);
if (origin.protocol !== "http:" || origin.hostname !== "127.0.0.1" || origin.origin !== apiOrigin) {
  throw new Error("Set VELORA_FRONTEND_API_ORIGIN to a numeric HTTP loopback origin.");
}

const proxy = {
  "/api/": {
    target: apiOrigin,
    rewrite: (path: string) => path.slice(4),
    followRedirects: false,
  },
};

export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: { proxy },
  preview: { proxy },
});
