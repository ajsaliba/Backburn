import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

// base "./" → the built viewer works from any folder or static host (Netlify), no backend needed.
export default defineConfig({
  base: "./",
  plugins: [react()],
  server: { port: 5173 },
});
