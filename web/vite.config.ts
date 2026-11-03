import react from "@vitejs/plugin-react";
import { defineConfig, type Plugin } from "vite";

/**
 * `vite build --mode site`: the copy of the viewer published inside the project website at /simulator/ (D97).
 * The website's rules apply to it: only its own files (Content-Security-Policy `default-src 'self'`; the fonts are
 * bundled from npm in both modes, D112), and the page text names the project only.
 */
function sitePage(): Plugin {
  return {
    name: "wildfire-site-page",
    transformIndexHtml(html) {
      return html
        .replace(/<meta name="description" content="[^"]*"/, '<meta name="description" content="Interactive 3D replay of the Wildfire Commander simulator: a fire on real Lebanese terrain, helicopters and engine crews."')
        .replace(/<title>[^<]*<\/title>/, "<title>Wildfire RL · Live viewer</title>");
    },
  };
}

// base "./" → the built viewer works from any folder or static host (Netlify, the website's /simulator/), no backend needed.
export default defineConfig(({ mode }) => ({
  base: "./",
  plugins: [react(), ...(mode === "site" ? [sitePage()] : [])],
  // Live mode (D124): /api goes to the Python live simulator (src/server/live.py), in dev and in `vite preview`.
  server: { port: 5173, proxy: { "/api": "http://127.0.0.1:8765" } },
  preview: { proxy: { "/api": "http://127.0.0.1:8765" } },
}));
