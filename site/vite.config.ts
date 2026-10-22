import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

// The page lives in client/; `vite build` writes it to build/client, which the Express server serves.
// In development Vite runs on 5174 (the 3D viewer in web/ uses 5173) and forwards /api to the Express server.
export default defineConfig({
  root: "client",
  plugins: [react()],
  build: {
    outDir: "../build/client",
    emptyOutDir: true,
  },
  server: {
    port: 5174,
    proxy: { "/api": "http://localhost:3001" },
  },
});
