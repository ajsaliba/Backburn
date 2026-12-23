// After `vite build` and `vite build --ssr src/entry-server.tsx` (npm run build:prerender, D260): makes the built page
// readable by search engines and link previews without running JavaScript.
//   1. build/client/index.html gets the page rendered to HTML inside <div id="root">, plus the content as JSON so
//      the browser can attach to that HTML instead of fetching /api/content;
//   2. its <head> gets the search and sharing tags from content.seo: title, description, canonical address,
//      Open Graph + Twitter card, and structured data (JSON-LD) describing the project;
//   3. build/client/robots.txt and build/client/sitemap.xml are written (the site, /simulator/ and /lookout/);
//   4. the stylesheet is inlined and the Latin Inter font preloaded, so the first paint waits for no other file (D261);
//   5. an Agentic Resource Discovery manifest (ARD, agenticresourcediscovery.org) lists the pages for AI agents, at
//      /.well-known/ard.json and /.well-known/ai-catalog.json (D261).
// The compiled server entry (build/ssr) is deleted afterwards: it is only needed here, never served.
import { mkdirSync, readdirSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import path from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";

const site = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const clientDir = path.join(site, "build/client");
const ssrDir = path.join(site, "build/ssr");

const { render, content, HERO_IMAGE } = await import(pathToFileURL(path.join(ssrDir, "entry-server.js")).href);
const seo = content.seo;
const page = `${seo.url}/`;
const image = `${seo.url}${seo.image}`;

/** Text placed inside an HTML attribute. */
const attr = (text) => text.replace(/&/g, "&amp;").replace(/"/g, "&quot;").replace(/</g, "&lt;");
/** JSON placed inside a <script> block: "<" escaped so the text can never close the block early. */
const json = (value) => JSON.stringify(value).replace(/</g, "\\u003c");

// Structured data (schema.org): lets search engines show the project as software with authors, licence and code.
const authors = content.credits.people.map((p) => ({ "@type": "Person", name: p.name }));
const structured = {
  "@context": "https://schema.org",
  "@graph": [
    { "@type": "WebSite", "@id": `${page}#website`, url: page, name: "Backburn", description: seo.description, inLanguage: "en" },
    {
      "@type": "SoftwareSourceCode",
      "@id": `${page}#software`,
      name: "Backburn",
      headline: content.project.title,
      description: content.project.summary,
      url: page,
      image,
      codeRepository: content.project.repo,
      license: "https://www.gnu.org/licenses/agpl-3.0.html",
      programmingLanguage: ["Python", "TypeScript"],
      keywords: seo.keywords.join(", "),
      author: authors,
      dateModified: content.updated,
    },
  ],
};

const head = [
  `<title>${attr(seo.title)}</title>`,
  `<meta name="description" content="${attr(seo.description)}" />`,
  `<link rel="canonical" href="${page}" />`,
  `<meta name="robots" content="index, follow, max-image-preview:large" />`,
  `<meta name="author" content="${attr(authors.map((a) => a.name).join(", "))}" />`,
  `<meta property="og:type" content="website" />`,
  `<meta property="og:site_name" content="Backburn" />`,
  `<meta property="og:title" content="${attr(seo.title)}" />`,
  `<meta property="og:description" content="${attr(seo.description)}" />`,
  `<meta property="og:url" content="${page}" />`,
  `<meta property="og:image" content="${image}" />`,
  `<meta property="og:image:width" content="2000" />`,
  `<meta property="og:image:height" content="1099" />`,
  `<meta property="og:image:alt" content="${attr(seo.imageAlt)}" />`,
  `<meta name="twitter:card" content="summary_large_image" />`,
  `<meta name="twitter:title" content="${attr(seo.title)}" />`,
  `<meta name="twitter:description" content="${attr(seo.description)}" />`,
  `<meta name="twitter:image" content="${image}" />`,
  // The hero picture is the largest thing on the first screen: ask for it first.
  `<link rel="preload" as="image" type="image/avif" imagesrcset="${HERO_IMAGE.avifSrcSet}" imagesizes="${HERO_IMAGE.sizes}" fetchpriority="high" />`,
  `<script type="application/ld+json">${json(structured)}</script>`,
  // The ARD manifest (written below), for AI agents and registries.
  `<link rel="ard" href="/.well-known/ard.json" type="application/ai-catalog+json" />`,
].join("\n    ");

const indexFile = path.join(clientDir, "index.html");
let html = readFileSync(indexFile, "utf8");
const replaced = (pattern, value) => {
  if (!pattern.test(html)) throw new Error(`prerender: index.html has no ${pattern}`);
  html = html.replace(pattern, value);
};
replaced(/<title>[^<]*<\/title>/, "");
replaced(/<meta\s+name="description"\s+content="[^"]*"\s*\/>/, "");
replaced(/<\/head>/, `  ${head}\n  </head>`);
replaced(
  /<div id="root"><\/div>/,
  `<div id="root">${render()}</div>\n    <script id="site-content" type="application/json">${json(content)}</script>`,
);
// The stylesheet blocked the first paint (an extra round trip before anything shows; PageSpeed Insights "render-blocking
// requests"). It is ~9 kB compressed, so it goes into the page itself. Its url(...) paths are absolute (/assets/...),
// so they still work from inside the page. The Latin Inter font is then preloaded, so it is not found only after the CSS.
const cssLink = html.match(/<link rel="stylesheet"[^>]*href="(\/assets\/[^"]+\.css)"[^>]*>/);
if (!cssLink) throw new Error("prerender: index.html has no stylesheet link");
const css = readFileSync(path.join(clientDir, cssLink[1]), "utf8");
if (/<\/style/i.test(css)) throw new Error("prerender: the stylesheet contains </style>, it cannot be inlined");
const font = readdirSync(path.join(clientDir, "assets")).find((f) => /^inter-latin-wght-normal-[\w-]+\.woff2$/.test(f));
if (!font) throw new Error("prerender: no inter-latin-wght-normal-*.woff2 in build/client/assets");
html = html.replace(
  cssLink[0],
  () => `<link rel="preload" href="/assets/${font}" as="font" type="font/woff2" crossorigin />\n    <style>${css}</style>`,
);
writeFileSync(indexFile, html.replace(/\n\s*\n/g, "\n"));

writeFileSync(
  path.join(clientDir, "robots.txt"),
  `# Every page may be crawled. (D260)\nUser-agent: *\nAllow: /\n\nSitemap: ${seo.url}/sitemap.xml\n`,
);

const pages = ["/", "/simulator/", "/lookout/"];
writeFileSync(
  path.join(clientDir, "sitemap.xml"),
  `<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n` +
    pages.map((p) => `  <url><loc>${seo.url}${p}</loc><lastmod>${content.updated}</lastmod></url>\n`).join("") +
    `</urlset>\n`,
);

// llms.txt (llmstxt.org): a short plain summary with the main links, for AI assistants and search tools that read it.
writeFileSync(
  path.join(clientDir, "llms.txt"),
  `# Backburn\n\n> ${seo.description}\n\n${content.project.summary}\n\n` +
    `## Pages\n\n` +
    `- [Project site](${seo.url}/): the problem, the approach, the simulator, the learning setup, the results and the team\n` +
    `- [Simulator](${seo.url}/simulator/): 3D replays of recorded episodes on real terrain, in the browser\n` +
    `- [Lookout demo](${seo.url}/lookout/): the dashboard that watches training runs on several PCs, with a pretend fleet\n` +
    `- [Source code](${content.project.repo}): GNU AGPL-3.0\n`,
);

// Agentic Resource Discovery (ARD v1.0) manifest: one entry per page, each with its address, media type and a few
// questions it answers. Served at both well-known paths, which ARD consumers read independently.
const host = new URL(seo.url).host;
const ard = {
  specVersion: "1.0",
  host,
  entries: [
    {
      identifier: `urn:air:${host}:page/home`,
      displayName: "Backburn project site",
      type: "text/html",
      url: page,
      description: content.project.summary,
      tags: seo.keywords,
      updatedAt: content.updated,
      representativeQueries: [
        "reinforcement learning for wildfire containment",
        "how can an AI commander dispatch firefighting helicopters and crews",
        "open-source wildfire simulator on real Lebanese terrain",
      ],
    },
    {
      identifier: `urn:air:${host}:page/simulator`,
      displayName: "Backburn simulator",
      type: "text/html",
      url: `${seo.url}/simulator/`,
      description: "3D replays of simulated wildfires on real Lebanese terrain, with helicopters, engine crews and drones, in the browser.",
      tags: ["wildfire simulator", "3D", "replay"],
      updatedAt: content.updated,
      representativeQueries: ["3D wildfire simulation in the browser", "replay a wildfire on real terrain"],
    },
    {
      identifier: `urn:air:${host}:page/lookout`,
      displayName: "Backburn Lookout demo",
      type: "text/html",
      url: `${seo.url}/lookout/`,
      description: "Dashboard for watching reinforcement learning training runs on several PCs, shown with a pretend fleet.",
      tags: ["training dashboard", "reinforcement learning"],
      updatedAt: content.updated,
      representativeQueries: ["dashboard to monitor reinforcement learning training on several PCs", "watch RL training progress remotely"],
    },
    {
      identifier: `urn:air:${host}:doc/llms`,
      displayName: "Backburn summary for language models",
      type: "text/markdown",
      url: `${seo.url}/llms.txt`,
      description: "A short plain summary of the project with its main links.",
      updatedAt: content.updated,
      representativeQueries: ["what is Backburn", "summary of the Backburn wildfire RL project"],
    },
  ],
};
mkdirSync(path.join(clientDir, ".well-known"), { recursive: true });
for (const name of ["ard.json", "ai-catalog.json"]) {
  writeFileSync(path.join(clientDir, ".well-known", name), `${JSON.stringify(ard, null, 2)}\n`);
}

rmSync(ssrDir, { recursive: true, force: true });
console.log(`prerender OK: index.html ${Math.round(html.length / 1024)} kB with the page as HTML, robots.txt, sitemap.xml (${pages.length} pages), llms.txt, ARD manifest, CSS inlined (${Math.round(css.length / 1024)} kB)`);
