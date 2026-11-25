import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

// LOOKOUT (D228). Built into dist/, which WATCHTOWER serves at http://127.0.0.1:8791 (configs/fleet.yaml ui).
// `npm run dev` (port 5174) sends /api to a WATCHTOWER running on this PC, for working on the page with live data.
export default defineConfig({
  base: "./",
  plugins: [react()],
  server: { port: 5174, proxy: { "/api": "http://127.0.0.1:8791" } },
  preview: { port: 4174, proxy: { "/api": "http://127.0.0.1:8791" } },
});
