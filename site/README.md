# Wildfire RL: project website

A one-page website that describes the Wildfire Containment RL project: the problem, the approach, the simulator, the
learning setup, the evaluation, the roadmap, the code and the team. It is not a simulator itself, but it ships the 3D
replay viewer (`../web`) at **`/simulator/`**, so visitors can watch recorded episodes in the browser.

- **Stack:** React 18 + TypeScript + Tailwind CSS 4 (built by Vite) · Node.js + Express 5 API · Cloudflare Workers
  in production
- **Text:** everything the page says is in [`shared/content.ts`](shared/content.ts)
- **Built by:** Antonios Saliba and Charbel Chaaya

| Day mode: the first section | Night mode: the first screen |
|---|---|
| ![The website in day mode: the key numbers and the first statement](../docs/figures/screens/site-hero-light.jpg) | ![The website in night mode: a recorded fire on the simulator's map](../docs/figures/screens/site-hero-dark.jpg) |

## The page
- **Header:** flame mark + "Wildfire RL", links to the sections (the current one is highlighted while you scroll),
  **Live viewer** and **View on GitHub** buttons. Below 1024 px the links fold into a menu button.
- **Sections, top to bottom:** Hero (title, tagline, *Open the live viewer* · *See how it works* · *Evaluation and
  results*, a viewer screenshot) · Problem · Approach · **Simulator** (the "Watch the simulator in your browser" panel
  with deep links into four recorded episodes, plus screenshots) · Learning · Evaluation (baselines only, with 95 %
  CIs) · Roadmap · Project (versions, stack, references) · Team (photos and names). Footer: section links, project
  links, credits and the last-updated date.
- **Look:** the simulator's colours in a large, spacious product layout (D141, D143): see-through header over an edge-to-edge
  map, big centred statements, thin lines, ticked lists, square buttons, and a pinned section where the five layers open one
  by one as you scroll. **Night by default, day mode from the header button**, shared with the viewer (colour tokens in
  [`client/src/index.css`](client/src/index.css)).
- **Motion:** on large screens a recorded fire spreads across the hero map with a running clock (pause button); sections
  arrive once as you scroll; the roadmap bar fills up to the current milestone (all of it once every milestone is done). Reduced-motion settings get the finished page.
- **Live viewer (`/simulator/`):** the viewer v2 built with `--mode site` (no course name, no external files, a
  "Project site" button back). Links like `/simulator/?run=<id>` open one episode.
- **LOOKOUT demo (`/lookout/`, D253):** the training-fleet console (`../fleet-ui`) built with `--mode demo`: three
  simulated training PCs in the browser, no hub. An **Open Lookout** button sits next to every **Launch simulator**.
- Mobile first (one column at phone width, tables scroll inside their card), skip link, keyboard focus ring, no
  smooth scrolling under `prefers-reduced-motion`, strict Content-Security-Policy (`default-src 'self'`).

| Simulator section (retaken 2026-12-06: the console picture shows the Side Brain button, D243) | Phone (375 px) |
|---|---|
| ![The Simulator section with the live viewer links](../docs/figures/screens/site-simulator.jpg) | ![The website on a phone](../docs/figures/screens/site-phone.jpg) |

## Run it
```
npm ci            # install (Node ≥ 22); the build also needs the viewer: npm ci --prefix ../web
npm run dev       # http://localhost:5174 (API on :3001); /simulator/ only exists in the built site
npm test          # tests
npm run build     # production build: page + viewer copy in build/client/simulator + LOOKOUT demo in build/client/lookout + server
npm start         # serve the build with Express (PORT, default 3001)
npm run cf:deploy # deploy to Cloudflare Workers
```

To refresh the screenshots: the site's viewer pictures in `client/public/images/` and the ones above come from the
built site (`npm run build && npm start`), captured with `node scripts/site-shots.mjs <out-dir>` in `../web`; the hero clip with `node scripts/site-hero-video.mjs <out-dir>`.

Full documentation (structure, request flow, design rules, CI, Cloudflare setup step by step, troubleshooting):
[`docs/how-site-works.md`](../docs/how-site-works.md).
