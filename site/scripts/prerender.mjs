// After `vite build` and `vite build --ssr src/entry-server.tsx` (npm run build:prerender, D260): makes the built page
// readable by search engines and link previews without running JavaScript.
//   1. build/client/index.html gets the page rendered to HTML inside <div id="root">, plus the content as JSON so
//      the browser can attach to that HTML instead of fetching /api/content;
//   2. its <head> gets the search and sharing tags from content.seo: title, description, canonical address,
//      Open Graph + Twitter card, and structured data (JSON-LD) describing the project;
//   3. build/client/robots.txt and build/client/sitemap.xml are written (the site, /simulator/ and /lookout/);
//   4. the stylesheet is inlined and the Latin Inter font preloaded, so the first paint waits for no other file (D261);
//   5. an Agentic Resource Discovery manifest (ARD, agenticresourcediscovery.org) lists an agent skill (SKILL.md) for
//      AI agents, at /.well-known/ard.json and /.well-known/ai-catalog.json (D261).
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

// Structured data (schema.org): lets search engines show the product, what it costs, its authors, licence and code.
const authors = content.credits.people.map((p) => ({ "@type": "Person", name: p.name, image: `${seo.url}${p.photo}`, sameAs: [p.linkedin] }));
const structured = {
  "@context": "https://schema.org",
  "@graph": [
    { "@type": "WebSite", "@id": `${page}#website`, url: page, name: "Backburn", alternateName: ["Backburn wildfire simulator"], description: seo.description, inLanguage: "en" },
    {
      "@type": "WebApplication",
      "@id": `${page}#app`,
      name: "Backburn",
      description: seo.description,
      url: `${seo.url}/simulator/`,
      image,
      applicationCategory: "EducationalApplication",
      operatingSystem: "Any",
      browserRequirements: "Requires JavaScript and WebGL",
      isAccessibleForFree: true,
      offers: { "@type": "Offer", price: "0", priceCurrency: "USD" },
      author: authors,
    },
    {
      "@type": "SoftwareSourceCode",
      "@id": `${page}#software`,
      name: "Backburn",
      headline: content.project.title,
      description: seo.description,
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
  // Proves to Google Search Console that this site is ours (D264).
  `<meta name="google-site-verification" content="${attr(seo.googleSiteVerification)}" />`,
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
  `<div id="root">${render()}</div>`,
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
  `# Backburn\n\n> ${seo.description}\n\n${content.project.tagline}\n\n` +
    `## Pages\n\n` +
    `- [Project site](${seo.url}/): the problem, the approach, the simulator, one fire under four responses, Lookout, common questions and the team\n` +
    `- [Simulator](${seo.url}/simulator/): 3D replays of recorded episodes on real terrain, in the browser\n` +
    `- [Lookout demo](${seo.url}/lookout/): the dashboard that watches training runs on several PCs, with a pretend fleet\n` +
    `- [Source code](${content.project.repo}): GNU AGPL-3.0\n`,
);

// Agentic Resource Discovery (ARD v1.0, agenticresourcediscovery.org): ARD lists resources made FOR agents (agent cards,
// MCP servers, agent skills), not web pages. Backburn's one such resource is an agent skill: a SKILL.md that tells an AI
// agent what the project is and how to open and read the simulator's recorded episodes. `host` is an object with a
// displayName (the schema's HostInfo); entries need identifier + type + url. Served at both well-known paths.
const host = new URL(seo.url).host;
const skillPath = "/agent-skills/backburn/SKILL.md";
const ard = {
  specVersion: "1.0",
  host: { displayName: "Backburn", identifier: seo.url, documentationUrl: content.project.repo },
  entries: [
    {
      identifier: `urn:air:${host}:skill/backburn`,
      displayName: "backburn",
      type: "application/agent-skills+md",
      url: `${seo.url}${skillPath}`,
      description:
        "Explore Backburn, an open-source reinforcement learning wildfire commander: find its pages and code, list the " +
        "recorded episodes and open any of them in the 3D simulator at a chosen minute.",
      tags: seo.keywords,
      updatedAt: content.updated,
      representativeQueries: [
        "show me a reinforcement learning agent fighting a wildfire",
        "open a wildfire simulation replay on real Lebanese terrain",
        "compare a wildfire dispatch rule against a do-nothing baseline",
      ],
    },
  ],
};
// The skill itself (Agent Skills format: YAML front matter with name + description, then instructions).
const skill = `---
name: backburn
description: Explore Backburn, an open-source reinforcement learning wildfire commander. Use to find its pages and code, list the recorded wildfire episodes with their results, and open one in the 3D simulator at a chosen minute.
---

# Backburn

${content.problem.intro}

## Pages

- Project site: ${page} (problem, approach, simulator, comparison of four responses, questions, team)
- Simulator: ${seo.url}/simulator/ (3D replays in the browser)
- Lookout demo: ${seo.url}/lookout/ (training dashboard with a pretend fleet)
- Source code: ${content.project.repo} (GNU AGPL-3.0)
- Short summary: ${seo.url}/llms.txt

## Recorded episodes

1. Fetch ${seo.url}/simulator/data/runs/index.json: a JSON list of episodes. Each has \`id\`, \`map\` (terrain tile),
   \`policy\` (who commanded: \`do_nothing\`, the \`nearest\` flames rule, or a trained RL model such as \`ppo\`; names ending
   in \`_demo1207\` are demo runs), \`seed\` and
   \`metrics\` (\`burned_ha\`, \`value_lost\`, \`water_used_L\`, \`flight_min\`, \`crews_caught\`, \`fire_out\`, \`minutes\`).
2. Open one: ${seo.url}/simulator/?run=<id>&t=<minute> (t = simulated minute, 0 to 360). Add \`&paused=1\` to start paused.
3. Compare policies on the same \`map\` and \`seed\`: lower \`burned_ha\` and \`value_lost\` are better. Report results only
   next to the baselines (do-nothing, nearest flames) on the same map and seed.
`;
mkdirSync(path.join(clientDir, ".well-known"), { recursive: true });
mkdirSync(path.join(clientDir, path.dirname(skillPath)), { recursive: true });
writeFileSync(path.join(clientDir, skillPath), skill);
for (const name of ["ard.json", "ai-catalog.json"]) {
  writeFileSync(path.join(clientDir, ".well-known", name), `${JSON.stringify(ard, null, 2)}\n`);
}

rmSync(ssrDir, { recursive: true, force: true });
console.log(`prerender OK: index.html ${Math.round(html.length / 1024)} kB with the page as HTML, robots.txt, sitemap.xml (${pages.length} pages), llms.txt, ARD manifest, CSS inlined (${Math.round(css.length / 1024)} kB)`);
