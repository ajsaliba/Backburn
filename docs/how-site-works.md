# How the project site works (`site/`)

The project site is a **descriptive** website: one page that explains the project from start to finish, covering the
problem, the approach, the simulator, the learning setup, the evaluation, the roadmap, the code and the team. Next to
the page it publishes the project's **3D viewer at `/simulator/`** (D97): visitors click "Open the live viewer" and
replay recorded episodes in their browser. The simulator itself (Python) does not run there; the viewer plays the
episode files in `web/public/data/`. It runs locally on Node.js + Express and is deployed on **Cloudflare Workers**.
Decisions: `PROJECT.md` §16 D83 (site), D84 (Cloudflare) and D97 (viewer at /simulator/), all proposed.

Contents: [Run it](#run-it) · [The pieces](#the-pieces-and-why-each-exists) · [How a request is answered](#how-a-request-is-answered) ·
[Design rules](#design-rules) · [Team photos](#team-photos) · [Checks](#checks-ci) ·
[Deploying to Cloudflare](#deploying-to-cloudflare) · [Common tasks](#common-tasks) · [Troubleshooting](#troubleshooting)

## Run it
Needs Node.js ≥ 22. All commands run in `site/`.
```
npm ci                 # once (exact versions from package-lock.json)
npm run dev            # Express API on :3001 + Vite page on http://localhost:5174 (proxies /api to :3001), live reload
npm test               # API, Worker, headers and content tests (Node's built-in test runner, through tsx)
npm run typecheck      # page, Express server and Cloudflare Worker (three tsconfig files)
npm run build          # type check, then the page → build/client, the Express server → build/server
npm start              # production on Node: one process serves the API and the built page on $PORT (default 3001)
npm run cf:dev         # build, then run the Cloudflare Worker locally (real Workers runtime) at http://localhost:8787
npm run cf:check       # bundle the Worker without deploying (what CI runs; no Cloudflare account needed)
npm run cf:deploy      # build and deploy to Cloudflare production (see "Deploying to Cloudflare")
npm run cf:preview -- my-test   # build and upload a preview version at https://my-test-wildfire-rl-site.<subdomain>.workers.dev
```

## The pieces and why each exists
```
site/
  shared/content.ts      ← ALL the text and numbers, typed (SiteContent), incl. the credits and photo paths.
                           The one file to edit when the project changes.
  shared/api.ts          ← the API rules (handleApi) + SECURITY_HEADERS, used by BOTH servers below
  server/app.ts          ← Express (Node): headers, /api/* via handleApi, then the built page (local + `npm start`)
  server/index.ts        ← listen on $PORT (kept apart so tests can start the app on a random port)
  server/app.test.ts     ← tests: endpoints, 404/405, page fallback, Worker = Express, _headers in sync, content rules
  worker/index.ts        ← Cloudflare Worker (production): /api/* via handleApi; everything else = static files
  wrangler.jsonc         ← Cloudflare config: Worker name, entry file, static-assets folder, SPA mode, run_worker_first
  client/index.html      ← the HTML shell Vite fills in
  client/src/App.tsx     ← loads the content (useContent.ts) and renders the sections top to bottom, then the footer
  client/src/sections/   ← one file per section: Hero, Problem, Approach, Simulator, Learning, Evaluation, Roadmap,
                           Project, Team
  client/src/components/ ← Header (sticky nav, mobile menu, active section, Logo) and ui.tsx (Section, Card, Pill,
                           StatGrid, Point, Figure, ButtonLink, aligned = subgrid row alignment)
  client/src/index.css   ← Tailwind 4 + the design tokens (light and dark colours, serif/sans fonts)
  client/public/_headers ← security + cache headers for the static files Cloudflare serves
  client/public/images/  ← 5 viewer v2 screenshots, 1600 × 1000, taken from the built site's /simulator/ copy
                           (web/scripts/site-shots.mjs; viewer-live.jpg) + team/ portraits (see below)
  scripts/check-viewer.mjs ← after `build:viewer`: the viewer copy has no course words (gzipped episodes included)
                           and loads nothing from other sites; the build fails otherwise
  build/client/simulator/ ← (built) the 3D viewer from web/, `vite build --mode site` (see "The live viewer" below)
  tsconfig*.json         ← page (tsconfig.json), Express (tsconfig.server.json, also compiles it), Worker (tsconfig.worker.json)
```

**Why a server at all for a descriptive page?** The brief asked for Node.js + Express. The server does real,
explainable work. It owns the content and serves it as JSON (`/api/content`), which the page renders, so another
client such as the slides or the viewer could read the same facts. It also sends security headers, caches hashed assets
for a year, and gives hosting and CI a health check (`/api/health`).

**Why two servers (Express and a Worker)?** Express is a Node.js program; Cloudflare Workers run a different runtime
(V8 isolates at the edge, no long-running Node process). So production on Cloudflare uses a tiny Worker, and Express stays
for local development, the CI smoke test and any Node host. Both call the same `handleApi()` in `shared/api.ts`, and a
test calls both and checks they answer byte for byte the same, so the two cannot drift apart.

**Why one shared TypeScript file for the content?** The server sends it and the page imports its *type*, so a renamed
field is a compile error on both sides, the same idea as `src/contract.py` ↔ `web/src/contract.ts`, without a second copy.

## The live viewer (`/simulator/`, D97)
`npm run build` runs `build:viewer` after the page: `npm --prefix ../web run build -- --mode site --outDir
../site/build/client/simulator`, then `scripts/check-viewer.mjs`. So the site needs `web/`'s dependencies too
(`npm ci --prefix ../web`; CI does it). The viewer is built with `base: "./"`, so its scripts and data load relative
to `/simulator/` (both servers redirect `/simulator` to `/simulator/`). `--mode site` (in `web/vite.config.ts`) makes it
follow this site's rules: no font CDN (CSP `default-src 'self'`; since D112 the viewer self-hosts the site's fonts from npm, in both modes), page text that names
the project only, and a "← Project site" link. The Simulator section opens it, or deep-links into one recorded episode
(`content.simulator.live.episodes`, `/simulator/?run=<id>`); a test checks every linked run exists in
`web/public/data/runs/index.json`. Its hashed assets are cached for a year (`/simulator/assets/*`, both servers). The
episodes are the sample set made by `scripts/make_sample_episode.py` (baselines only); new ones appear on the next build.

## How a request is answered
```
                 ┌─ locally / Node host ───────────────────────────┐   ┌─ Cloudflare (production) ─────────────────────┐
browser ──GET──► │ Express (server/app.ts)                         │   │ /api/*  → Worker (worker/index.ts)            │
                 │   /api/*  → handleApi()  (shared/api.ts)        │   │             → handleApi() (shared/api.ts)     │
                 │   /assets/* → hashed files, cached 1 year       │   │ other   → static file from build/client       │
                 │   other   → file from build/client, else index  │   │           (unknown path → index.html, SPA)    │
                 └─────────────────────────────────────────────────┘   │ headers from client/public/_headers           │
                                                                       └───────────────────────────────────────────────┘
```
Then in the browser: `useContent()` fetches `/api/content` → `App` passes each part to its section component. While
loading the page shows "Loading…"; if the API fails it says so and suggests starting the server.

API: `GET /api/health` → `{ "status": "ok", "updated": "<date>" }` · `GET /api/content` → the `SiteContent` object
(cached 5 min) · any other `/api` path → 404 `{ "error": "Not found" }` · a method other than GET/HEAD → 405.

## Design rules
- **Look: modelled on claude.com** (team request 2026-10-22). Ivory page `#FAF9F5`, ink `#141413`, warm greys
  `#5E5D59`/`#87867F`, soft borders `#D1CFC5`/`#E8E6DC`, beige panels `#F0EEE6`, one clay accent `#D97757`; headings in a
  light serif, text in a sans; dark 8 px-radius buttons; white cards with 16 px corners; alternating sections on large
  rounded beige panels (`<Section panel>`); code and the team on dark blocks. Values measured on claude.com with
  Playwright. Only the style is borrowed: no Claude/Anthropic name, logo or fonts. Anthropic's fonts are proprietary, so
  the site self-hosts open look-alikes, **Source Serif 4** (headings) and **Inter** (text), via `@fontsource-variable`.
- **No course framing** (team request 2026-10-22). The site never mentions the course code, university, semester or
  instructor (a test in `server/app.test.ts` checks the content). Images must not show it either: the viewer
  screenshots are taken from the site's own `/simulator/` copy (built with `--mode site`, no course name), never from
  `npm --prefix web run dev/preview`, whose header says "Live viewer · COE550". Refreshed 2026-10-31 with viewer v2.
- **Credits.** The Team section (round profile pictures + names) and the footer credit **Antonios Saliba and Charbel Chaaya**
  (`content.credits`; tests check both names and that each photo file exists).
- **Straight to the point.** One page, nine sections, short sentences. Every number is copied from `PROJECT.md` or
  `README.md`; nothing is invented. When the project changes, update `shared/content.ts` (and `updated`) in the same PR.
- **Honest results** (CLAUDE.md rule 5). The results table shows only baselines; the "Where RL stands" note says PPO
  has not trained yet. An RL number may be added only next to its baselines (rule 2).
- **Aligned rows.** Cards and points that sit side by side share row tracks through CSS subgrid (`<Card rows={n}>`, `<Point rows>`, `aligned(n)` in `components/ui.tsx`): in one row every title, tag line and body starts at the same height even when a title wraps. Any new grid of cards uses it; the direct children of the card are the rows. Measured 2026-10-22: 0.0 px misalignment in all 9 card rows at 1280 px.
- **Tokens, not raw colours.** Use `bg-surface`, `bg-panel`, `text-muted`, `border-line`, `text-accent-ink`,
  `bg-inverse`, … from `index.css`; they switch with the system's light/dark setting. No hex values in components.
- **Responsive.** Mobile first: single column at phone width (20 px gutters), grids from `md`/`lg`; the nav collapses
  into a menu below `lg`; wide tables scroll inside their card, never the page. Checked at 375 px and ≥ 1280 px.
- **Accessible.** Skip link, `aria-current` on the active nav link, `aria-expanded` on the menu button, real `<table>`
  with `<caption>`/`scope`, alt text on every image, visible focus ring, smooth scrolling off for
  `prefers-reduced-motion`.
- **No external requests.** Self-hosted fonts and local images only, so the strict Content-Security-Policy
  (`default-src 'self'`) holds. Adding a font CDN or analytics means changing `SECURITY_HEADERS` in `shared/api.ts`
  **and** `client/public/_headers` (a test fails if they differ).

## Team photos
`client/public/images/team/antonios-saliba.jpg` and `charbel-chaaya.jpg`: 480 × 480 px squares, JPEG quality 84,
centred on the face with the head about 47 % of the height and its top at about 12 %, so both look the same size in
their circle (`rounded-full`, 80 px on phones, 96 px from `sm`). Photos supplied by the team on 2026-10-22. To replace
one: crop the new photo to a square with the same head size and position, resize to 480 × 480, save it under the same
name (or change `photo` in `content.credits`), and run `npm test` (it checks the file exists).

## Checks (CI)
| Workflow | When | What |
|---|---|---|
| `.github/workflows/site.yml` | PRs and pushes touching `site/` or `web/` | `npm ci` (site and `../web`) → type check (page, server, Worker) → `npm test` → `npm run build` (page + viewer) → start the built Express server and call `/api/health`, `/api/content`, `/`, `/simulator/` and its run list → `npm run cf:check` (Worker bundles; nothing deployed) → artifact `site-build` |
| `.github/workflows/deploy-site.yml` | a PR into `main` touching `site/` or `web/` is opened/updated; a merge into `main`; by hand | **preview** job (PRs): `npm test` → `npm run cf:preview -- pr-<number>` → comments the preview URL on the PR (one comment, updated per push). **production** job (merge/manual): `npm test` → `npm run cf:deploy`. Both skip with a notice until the two Cloudflare secrets exist (and for PRs from forks) |
| `.github/workflows/security.yml` | lockfile changes, Mondays | `npm audit --audit-level=high` on `site/package-lock.json` |

Details of every workflow: `docs/how-ci-works.md`.

## Deploying to Cloudflare
The site runs on **Cloudflare Workers with static assets**: Cloudflare stores `build/client` and serves it from its
edge network; the Worker in `worker/index.ts` answers only `/api/*`. The free plan is enough (100,000 Worker requests
per day; static files do not count). Cloudflare recommends Workers over Pages for new projects; this setup is the
same thing a Pages site with Functions would give, in one config file.

### One-time setup (repo owner)
1. **Cloudflare account**: sign up at dash.cloudflare.com (free). Note the **Account ID** (Workers & Pages → right-hand
   side).
2. **First deploy from a laptop** (creates the Worker):
   ```
   cd site
   npx wrangler login        # opens the browser once, stores a token for wrangler
   npm run cf:deploy         # builds, then uploads; prints https://wildfire-rl-site.<subdomain>.workers.dev
   ```
3. **Automatic deploys from GitHub**: Cloudflare dashboard → My Profile → API Tokens → Create Token → template
   **"Edit Cloudflare Workers"** → limit it to your account → leave **Client IP Address Filtering** empty (GitHub's
   runners use changing IPs; a filtered token fails with `code: 9109`) → create. In GitHub: repository → Settings → Secrets and
   variables → Actions → add `CLOUDFLARE_API_TOKEN` (the token) and `CLOUDFLARE_ACCOUNT_ID`. From then on
   (`deploy-site.yml`):
   - every **PR into `main`** that touches `site/` gets its own **preview** at
     `https://pr-<number>-wildfire-rl-site.<subdomain>.workers.dev`, linked in a PR comment and refreshed on every push;
     the live site does not change;
   - every **merge into `main`** deploys to **production** (`https://wildfire-rl-site.<subdomain>.workers.dev`);
   - Actions → Deploy site → Run workflow deploys production by hand.
   A refused upload turns the "Deploy" / "Upload preview" step red (the workflow runs bash with pipefail); the
   Cloudflare error is at the end of that step's log.
   The first upload must be a production deploy (step 2 or a manual run): previews can only be added to a Worker that
   exists.
4. **Own domain** (optional): Cloudflare dashboard → Workers & Pages → `wildfire-rl-site` → Settings → Domains &
   Routes → Add → Custom domain (the domain must be on the same Cloudflare account).

### What gets uploaded
`npm run cf:deploy` = `npm run build` (type check, `vite build` → `build/client`, the viewer → `build/client/simulator`,
`tsc` → `build/server`) then
`wrangler deploy`, which bundles `worker/index.ts` (+ `shared/`) and uploads it with the files of `build/client`,
including `_headers`. Only changed files are uploaded. `build/server` (Express) is not used on Cloudflare.

### Settings in `wrangler.jsonc`
| Key | Value | Why |
|---|---|---|
| `name` | `wildfire-rl-site` | the Worker's name and the first part of its `workers.dev` URL |
| `main` | `worker/index.ts` | the Worker code (the API) |
| `compatibility_date` | `2026-10-01` | pins the Workers runtime behaviour; move forward on purpose and re-test |
| `assets.directory` | `./build/client` | what `vite build` produced |
| `assets.not_found_handling` | `single-page-application` | unknown paths get `index.html` |
| `assets.run_worker_first` | `["/api/*"]` | only API calls run the Worker; every other request is a static file |
| `workers_dev` · `preview_urls` | `true` · `true` | the `workers.dev` address, and one URL per preview version (`<alias>-wildfire-rl-site…`) |
| `observability.enabled` | `true` | request logs in the dashboard (Workers → `wildfire-rl-site` → Logs) |

### Roll back
Cloudflare dashboard → Workers & Pages → `wildfire-rl-site` → Deployments → pick an earlier version → Rollback. Or
revert the commit on `main`; the deploy workflow then publishes the reverted site.

### Other hosts
Any Node ≥ 22 host also works without Cloudflare: `npm ci && npm run build && npm start`, with `PORT` set by the host.

## Common tasks
- **Change a number or sentence:** edit `shared/content.ts`, bump `updated`, `npm test`. (Skill `/site-dev`.)
- **Add a result:** only next to its baselines, same set and seeds; rewrite `evaluation.honesty` (rules 2 and 5).
- **Add a section:** a file in `client/src/sections/`, render it in `App.tsx`, add its `id` to `NAV` in `Header.tsx`.
- **Add an API route:** a branch in `handleApi()` (`shared/api.ts`) + a test; both Express and the Worker get it.
- **Change a security header:** `SECURITY_HEADERS` in `shared/api.ts` and `client/public/_headers` together.

## Troubleshooting
| Symptom | Cause and fix |
|---|---|
| Page says "The page content could not be loaded" | the API is not running: use `npm run dev` (not `npx vite` alone), or `npm start` after a build |
| `npm start` shows only JSON 404s | no build yet: `npm run build` first (the server serves `build/client` only when it exists) |
| `wrangler deploy` says "not authenticated" | run `npx wrangler login`, or set `CLOUDFLARE_API_TOKEN` + `CLOUDFLARE_ACCOUNT_ID` |
| Deploy workflow green but nothing deployed | the secrets are missing (or the PR comes from a fork); the run shows a notice saying so |
| Preview job fails on the first PR | the Worker does not exist yet: deploy production once (merge, manual run or `npm run cf:deploy`) |
| No preview link on the PR | the upload worked but no URL was printed: check that preview URLs are on (Workers → `wildfire-rl-site` → Settings → Domains & Routes); the run summary still names the version |
| Fonts or images blocked in the browser console | something loads from another origin; the CSP allows only this site's own files |
| `npm ci` warns about esbuild / workerd install scripts | npm's `allow-scripts` notice; the binaries still come from their platform packages, the build works |
