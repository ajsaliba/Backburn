import react from "@vitejs/plugin-react";
import { defineConfig, type Plugin } from "vite";

/**
 * `vite build --mode site`: the copy of the viewer published inside the project website at /simulator/ (D97).
 * The website's rules apply to it: only its own files (Content-Security-Policy `default-src 'self'`; the fonts are
 * bundled from npm in both modes, D112), and the page text names the project only.
 */
function sitePage(): Plugin {
  // Search and link-preview tags (D260). The address is the website's (site/shared/content.ts `seo.url`).
  const url = "https://backburn-site.ajsaliba.workers.dev/simulator/";
  const image = "https://backburn-site.ajsaliba.workers.dev/images/viewer-fire.jpg";
  const title = "Backburn simulator · 3D wildfire replay on real terrain";
  const description =
    "Replay simulated wildfires in 3D on real Lebanese terrain: watch helicopters, engine crews and drones sent by a " +
    "reinforcement learning commander or by dispatch rules. Runs in the browser.";
  const head = [
    `<link rel="canonical" href="${url}" />`,
    `<meta property="og:type" content="website" />`,
    `<meta property="og:site_name" content="Backburn" />`,
    `<meta property="og:title" content="${title}" />`,
    `<meta property="og:description" content="${description}" />`,
    `<meta property="og:url" content="${url}" />`,
    `<meta property="og:image" content="${image}" />`,
    `<meta name="twitter:card" content="summary_large_image" />`,
  ].join("\n    ");
  // Padding, not margin: a top margin would collapse into <body> and move it when React replaces this (layout shift).
  // Shown until the viewer's script starts (React then replaces it), and read by search engines that don't run scripts.
  const intro =
    `<main style="max-width:40rem;margin:0 auto;padding:20vh 16px 0;line-height:1.5">` +
    `<h1>Backburn simulator: 3D wildfire replay</h1>` +
    `<p>${description}</p>` +
    `<p>Loading the viewer… <a href="/">About the Backburn project</a></p></main>`;
  return {
    name: "backburn-site-page",
    // "post": after Vite has added its own tags, so the bundle (with the hashed font file names) is known.
    transformIndexHtml: {
      order: "post",
      handler(html, ctx) {
        // Preload the Latin Inter font: without it the text first shows in a fallback font and the layout jumps when
        // Inter arrives (PageSpeed Insights: layout shift from a web font, D260).
        const font = Object.keys(ctx.bundle ?? {}).find((f) => /inter-latin-wght-normal-[\w-]+\.woff2$/.test(f));
        const preload = font ? `\n    <link rel="preload" href="./${font}" as="font" type="font/woff2" crossorigin />` : "";
        return html
          .replace(/<meta name="description" content="[^"]*"/, `<meta name="description" content="${description}"`)
          .replace(/<title>[^<]*<\/title>/, `<title>${title}</title>\n    ${head}${preload}`)
          .replace('<div id="root"></div>', `<div id="root">${intro}</div>`);
      },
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
