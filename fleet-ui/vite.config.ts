import react from "@vitejs/plugin-react";
import { defineConfig, type Plugin } from "vite";

/**
 * `vite build --mode demo`: the public demo published with the project website at /lookout/ (D253). Its page gets
 * the search and link-preview tags (D260); the address is the website's (site/shared/content.ts `seo.url`). The copy
 * WATCHTOWER serves on a training PC is built without them.
 */
function demoPage(): Plugin {
  const url = "https://backburn-site.ajsaliba.workers.dev/lookout/";
  const image = "https://backburn-site.ajsaliba.workers.dev/images/hero-map.jpg";
  const title = "Backburn Lookout · Training fleet dashboard (demo)";
  const description =
    "Lookout is the Backburn dashboard for watching reinforcement learning training runs across several PCs: " +
    "progress, health and remote commands. This demo runs a pretend fleet in your browser.";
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
  // Shown until the script starts (React then replaces it), and read by search engines that don't run scripts.
  const intro =
    `<main style="max-width:40rem;margin:0 auto;padding:20vh 16px 0;line-height:1.5">` +
    `<h1>Backburn Lookout: training fleet dashboard</h1>` +
    `<p>${description}</p>` +
    `<p>Loading the demo… <a href="/">About the Backburn project</a></p></main>`;
  return {
    name: "backburn-lookout-demo-page",
    // "post": after Vite has added its own tags, so the bundle (with the hashed font file names) is known.
    transformIndexHtml: {
      order: "post",
      handler(html, ctx) {
        // Preload the Latin Inter font: without it the text first shows in a fallback font and the layout jumps when
        // Inter arrives (PageSpeed Insights: layout shift from a web font, D260).
        const font = Object.keys(ctx.bundle ?? {}).find((f) => /inter-latin-wght-normal-[\w-]+\.woff2$/.test(f));
        let preload = font ? `\n    <link rel="preload" href="./${font}" as="font" type="font/woff2" crossorigin />` : "";
        // The help dialog opens on the first visit and is the largest thing on screen; its contour-line background
        // (topo-night / topo-day, by colour scheme) is only found once the CSS is read. Ask for the one the visitor's
        // colour scheme shows, first (PageSpeed Insights "LCP request discovery", D262).
        for (const [name, scheme] of [["topo-night", "dark"], ["topo-day", "light"]]) {
          const file = Object.keys(ctx.bundle ?? {}).find((f) => new RegExp(`${name}-[\\w-]+\\.svg$`).test(f));
          if (file) preload += `\n    <link rel="preload" href="./${file}" as="image" type="image/svg+xml" media="(prefers-color-scheme: ${scheme})" fetchpriority="high" />`;
        }
        // Inline the stylesheet (~8 kB compressed) so the first paint waits for no other file ("render-blocking
        // requests"). Its url(./x) paths are relative to assets/, so they are rewritten to ./assets/x for the page.
        const cssName = Object.keys(ctx.bundle ?? {}).find((f) => /^assets\/index-[\w-]+\.css$/.test(f));
        const cssAsset = cssName ? ctx.bundle?.[cssName] : undefined;
        if (cssAsset && cssAsset.type === "asset" && typeof cssAsset.source === "string" && !/<\/style/i.test(cssAsset.source)) {
          const css = cssAsset.source.replace(/url\((["']?)\.\//g, "url($1./assets/");
          html = html.replace(new RegExp(`<link rel="stylesheet"[^>]*href="\\./${cssName}"[^>]*>`), () => `<style>${css}</style>`);
        }
        return html
          .replace(/<meta name="description" content="[^"]*"/, `<meta name="description" content="${description}"`)
          .replace(/<title>[^<]*<\/title>/, `<title>${title}</title>\n    ${head}${preload}`)
          .replace('<div id="root"></div>', `<div id="root">${intro}</div>`);
      },
    },
  };
}

// LOOKOUT (D228). Built into dist/, which WATCHTOWER serves at http://127.0.0.1:8791 (configs/fleet.yaml ui).
// `npm run dev` (port 5174) sends /api to a WATCHTOWER running on this PC, for working on the page with live data.
export default defineConfig(({ mode }) => ({
  base: "./",
  plugins: [react(), ...(mode === "demo" ? [demoPage()] : [])],
  server: { port: 5174, proxy: { "/api": "http://127.0.0.1:8791" } },
  preview: { port: 4174, proxy: { "/api": "http://127.0.0.1:8791" } },
}));
