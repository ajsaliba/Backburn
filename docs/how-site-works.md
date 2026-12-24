# How the project site works (`site/`)

The project site presents Backburn as a **product** (D267): one page in plain words that shows the problem, the approach,
the simulator, one fire under four responses, Lookout, common questions and the team. Methods, numbers and versions stay in
this repository. Next to the page it publishes the project's **3D viewer at `/simulator/`** (D97), where visitors replay
recorded episodes in their browser. The simulator itself (Python) does not run there; the viewer plays the
episode files in `web/public/data/`. It runs locally on Node.js + Express and is deployed on **Cloudflare Workers**.
Decisions: `PROJECT.md` §16 D83 (site), D84 (Cloudflare), D97 (viewer at /simulator/) and D267 (product site), all proposed.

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
npm run cf:preview -- my-test   # build and upload a preview version at https://my-test-backburn-site.<subdomain>.workers.dev
```

## The pieces and why each exists
```
site/
  shared/content.ts      ← ALL the text and numbers, typed (SiteContent), incl. the credits and photo paths.
                           The one file to edit when the project changes.
  shared/api.ts          ← the API rules (handleApi) + SECURITY_HEADERS, used by BOTH servers below
  server/app.ts          ← Express (Node): headers, rate limit (600/min per address, D263), /api/* via handleApi, then
                           the built page (local + `npm start`)
  server/index.ts        ← listen on $PORT (kept apart so tests can start the app on a random port)
  server/app.test.ts     ← tests: endpoints, 404/405, page fallback, Worker = Express, _headers in sync, content rules
  worker/index.ts        ← Cloudflare Worker (production): /api/* via handleApi; everything else = static files
  wrangler.jsonc         ← Cloudflare config: Worker name, entry file, static-assets folder, SPA mode, run_worker_first
  client/index.html      ← the HTML shell Vite fills in (scripts/prerender.mjs then adds the page and the search tags)
  client/src/entry-server.tsx ← the page rendered to HTML at build time (D260); scripts/prerender.mjs writes it,
                           robots.txt, sitemap.xml and llms.txt into build/client
  client/src/App.tsx     ← loads the content (useContent.ts) and renders the sections top to bottom, then the footer
  client/src/sections/   ← one file per section: Hero, Problem, Approach, Simulator, Compare, Lookout,
                           Questions, Team
  client/src/components/ ← Header (sticky nav, mobile menu, active section, Logo) and ui.tsx (NAV, Statement, SplitHeading, Photo, Panels, Cell,
                           Checks, StatGrid, ButtonLink, aligned = subgrid row alignment); theme.ts is night/day
  client/src/useReveal.ts, usePress.ts, useHeroClip.ts, useStickySteps.ts ← scroll entrances; the hero clip and its clock; the pinned section
  client/src/index.css   ← Tailwind 4 + the design tokens (night and day colours, font, .label, .console-dark, .map-scrim)
  client/public/video/   ← hero-fire.webm, the hero clip (web/scripts/site-hero-video.mjs)
  client/public/_headers ← security + cache headers for the static files Cloudflare serves
  client/public/images/  ← hero-map.jpg + 3 viewer screenshots + 2 top views, 1600 px wide or less, taken from the built site's /simulator/ copy
                           (web/scripts/site-shots.mjs; viewer-live.jpg) + compare-*, simulator-*, lookout-* AVIFs at 800 and 1600 px + team/ portraits (see below)
  scripts/seo.ts         ← `npm run seo:check` / `seo:accept`: search tags fit the page and were reviewed (D267)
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
../site/build/client/simulator`, then `site/scripts/check-viewer.mjs`. So the site needs `web/`'s dependencies too
(`npm ci --prefix ../web`; CI does it). The viewer is built with `base: "./"`, so its scripts and data load relative
to `/simulator/` (both servers redirect `/simulator` to `/simulator/`). `--mode site` (in `web/vite.config.ts`) makes it
follow this site's rules: no font CDN (CSP `default-src 'self'`; since D112 the viewer self-hosts the site's fonts from npm, in both modes), page text that names
the project only, and a "← Project site" link. The Simulator section opens it; the Compare section deep-links into the chosen
episode (`content.compare.responses`, `/simulator/?run=<id>`); a test checks that every linked run exists in
`web/public/data/runs/index.json` with the burned area and time the page shows. Its hashed assets are cached for a year (`/simulator/assets/*`, both servers). The
episodes are the sample set made by `scripts/make_sample_episode.py` (baselines) plus the 2026-12-07 demo fires, which
add the learned commanders; new ones appear on the next build.

## The LOOKOUT demo (`/lookout/`, D253)

`npm run build` then runs `build:lookout`: `npm --prefix ../fleet-ui run build -- --mode demo --outDir
../site/build/client/lookout`, then `check-viewer.mjs lookout` (same word and external-file rules). So the site also
needs `fleet-ui/`'s dependencies (`npm ci --prefix ../fleet-ui`; CI and the deploy do it). In `--mode demo` the
training-fleet console runs a simulated fleet in the browser (`fleet-ui/src/lib/demo.ts`) instead of talking to a
WATCHTOWER hub, so the public page controls nothing real. **Open Lookout** sits next to every **Launch simulator**
(`content.project.lookout`; in the header only from 1400 px wide, where the nav has room). Both servers redirect
`/lookout` to `/lookout/` and cache `/lookout/assets/*` for a year.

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
The built `index.html` already holds the whole page as HTML and the content as JSON (`npm run build:prerender`, D260,
see "Search engines" below), so in the browser `main.tsx` hydrates it and nothing is fetched. In development (`npm run
dev`, no prerender) `useContent()` fetches `/api/content` → `App` passes each part to its section component; while
loading the page shows "Loading…", and if the API fails it says so and suggests starting the server.

API: `GET /api/health` → `{ "status": "ok", "updated": "<date>" }` · `GET /api/content` → the `SiteContent` object
(cached 5 min) · any other `/api` path → 404 `{ "error": "Not found" }` · a method other than GET/HEAD → 405.

## Search engines (D260)

Search engines and link previews read the HTML before any script runs, so the build writes everything they need into it:

- `client/src/entry-server.tsx` renders `App` to HTML; `site/scripts/prerender.mjs` puts that HTML in `build/client/index.html`
  and the head tags from `content.seo` (`main.tsx` hydrates it with `content` from its own bundle, never read back from
  the page, D263):
  title, description, canonical address, Google Search Console verification (D264), Open Graph + Twitter card,
  preload of the hero picture, schema.org JSON-LD
  (`WebSite` + `WebApplication` + `SoftwareSourceCode`). It also writes `robots.txt`, `sitemap.xml` (`/`, `/simulator/`, `/lookout/`) and
  `llms.txt`.
- **The tags follow the text (D267, skill `/site-seo`).** `site/scripts/seo.ts` checks the title (≤ 60 characters), the
  description (70-160) and that the search phrase `seo.phrase` is in the title, the description and the headline. It also
  keeps a hash of all page text in `shared/seo-review.json`: after any text change the check fails until someone has looked
  at the tags and run `npm run seo:accept`. `npm test` runs it (so CI does too), and Claude's Stop hook
  `.claude/hooks/seo_gate.py` runs it before Claude finishes. The check knows that the text changed, not whether the new tags
  are good: that part is the review.
- Components must render the same on the server as in the browser: read `window`, `localStorage` or `matchMedia` only
  in effects, and use `useBrowserLayoutEffect` instead of `useLayoutEffect`.
- The simulator and Lookout set their own tags in their site builds (`sitePage` in `web/vite.config.ts`, `demoPage` in
  `fleet-ui/vite.config.ts`): title, description, canonical, Open Graph, a short intro inside `#root` that React replaces,
  and a preload of the Latin Inter font (it caused a layout shift). Lookout's demo build also inlines its stylesheet and
  preloads the help dialog's contour background for each colour scheme (D262).
- The hero picture is AVIF at 800, 1400 and 2000 px (`hero-map-*.avif`) with `hero-map.jpg` as the fallback. Remake
  them from a new `hero-map.jpg` with Pillow (quality 30) when the picture changes.
- The stylesheet is inlined into `index.html` and the Latin Inter font preloaded (D261): the first paint needs no other
  file. An ARD manifest (Agentic Resource Discovery, for AI agents) is written to `/.well-known/ard.json` and
  `/.well-known/ai-catalog.json`. It lists one agent skill, `/agent-skills/backburn/SKILL.md` (how an agent finds the
  pages and opens recorded episodes); both are written by `site/scripts/prerender.mjs`, so update the skill text there
  when the simulator's links or the runs index change.
- After a deploy: check each page on https://pagespeed.web.dev/, and submit `sitemap.xml` in Google Search Console.

## Design rules
- **Look: the simulator's colours in a large, spacious product layout** (team request 2026-11-08, D141 + D143; replaces the
  earlier look of D83). Colours since V7 "Fireline" (D205), the same as the viewer's: char surfaces `#12100E`, ash text,
  **Nomex yellow `#F5C400`** for the main action and selection (a wildland firefighter's shirt), an ember red-orange for fire,
  blue for water, green and amber for status; day mode is parchment `#F2EFE8`. Wildfire-tool details (the numbered "01 / Problem" labels
  above the headlines were removed in D267): the bands lie on faint topographic
  contour lines (`.topo`, decorative); a heat line (ember → yellow) under the solid header and as the hero's progress bar;
  the hero's readout is a REPLAY feed line whose dot pulses only while the clip plays (its pause button stops it). The structure follows the UX of idealworks.com (patterns
  only, none of its code, text, images or colours): a see-through fixed header over an edge-to-edge hero, the headline in
  the middle and the tagline + one action at the bottom right; large centred statements (`Statement`, `.display`) with a lot
  of space in Problem, Approach and Team, and headline left + text right (`SplitHeading`) in the product sections; columns opened by a thin line (`Panels` + `Cell`); ticked lists (`Checks`); square buttons with an arrow; a closing
  band and a dark footer. **One font family on the whole site and the viewer (D206): Inter**, self-hosted via
  `@fontsource-variable`, medium weight, tight tracking; `font-mono` maps to Inter too, figures are tabular.
  The **pinned section** (`Approach.tsx`, `useStickySteps.ts`): from 1024 px the picture and the list stay on screen while the
  page scrolls and each of the five layers opens in turn; a closed title is a button that scrolls to it; `short:` classes
  compact it on low screens; on a phone it is a plain sequence.
  **Night is the default; day mode** is the header button (`client/src/theme.ts`, `data-theme="light"`), stored under the
  viewer's `viewer-theme` key, so the choice holds on both. The hero and footer stay dark in both themes (`.console-dark`
  sets the dark tokens again for everything inside).
- **The viewer at `/simulator/` has the same design** (D144): same colours, square corners, thin lines and type, so the site and
  the tool read as one product. Changing its map size means retaking `hero-map.jpg` and the clip together.
- **Motion (D142).** No animation library: CSS for everything that plays once, small hooks for what follows the clock.
  The hero plays a real recorded fire over the map (`client/public/video/hero-fire.webm`, 1.8 MB, 7 s, from
  `web/scripts/site-hero-video.mjs`), on screens of 1024 px and up only. `useHeroClip.ts` turns the video's position into the
  simulator clock, stops decoding off screen, has a pause button, and fades to the matching still (`hero-map.jpg`) between runs.
  Entrances: the headline leads the hero (`.enter`); `useReveal.ts` plays each element's entrance once as it scrolls in
  (`data-reveal`, and `data-reveal-group` for joined cells). The
  readouts below the hero count up when they come into view. Since D206 a section's statement arrives as one
  choreographed entrance (the headline rises out of a mask, the intro follows),
  column rules draw left to right in the columns' wave (`.rule-draw`), one yellow underline glides to the section in view (`Header.tsx`, transform only), the yellow
  button gets a light sweep on hover, and a heat line under the header shows reading progress (a CSS scroll-driven
  animation, hidden where the browser lacks it). Rules: one entrance per
  container; only `opacity` and `transform`; under `prefers-reduced-motion` the finished page, no video, no count-up; hidden
  states exist only under `html.motion`, set by the script, so content can never stay hidden if it fails.
- **Clicks (D268).** Every button has the class `press`: it shrinks a little while held, and `usePress.ts` (one listener for
  the page) plays a flash from the pressed point and sends the arrow out and back. Wide rows (questions, responses) only
  flash. In Questions an answer slides open and closed (340 / 260 ms) and a click in mid-slide turns it around; it is still a
  native `<details>`. This is the one place that animates `height`: the rows below have to move with it. Reduced motion:
  no press effect, answers open at once.
- **Social links (D268).** Backburn's profiles are `content.project.social` (footer: Instagram, LinkedIn, GitHub, X, TikTok); an
  entry with `href: null` stays hidden until its address is known, so the page never links to a stranger's account. Each
  person's `linkedin` shows under their name. The marks are Simple Icons (CC0) in `components/SocialLink.tsx`.
- **Open-source framing only** (team request 2026-10-22; the project is open source since 2026-12-08). The site never
  mentions a course code, university, semester or instructor (a test in `server/app.test.ts` checks the content).
  Images must not show it either: the viewer screenshots are taken from the site's own `/simulator/` copy (built with
  `--mode site`). Refreshed 2026-10-31 with viewer v2.
- **Credits.** The Team section (round profile pictures + names) and the footer credit **Antonios Saliba and Charbel Chaaya**
  (`content.credits`; tests check both names and that each photo file exists).
- **Compare (D267)**, the page's one interactive piece: the fire `val_bentael_01_28_v2` under four responses. The four
  pictures share one camera, so choosing a response fades only the fire. The choices are native radio buttons (arrow keys and
  screen readers work without extra code), and "Watch this replay" opens the chosen episode.
- **Plain words.** One page, short sentences, no technical terms outside Problem, Approach and Team, whose text is fixed by
  the team. Every number is copied from `PROJECT.md`, `README.md` or a recorded episode; nothing is invented. When the project changes, update `shared/content.ts` (and `updated`) in the same PR.
- **Honest results** (CLAUDE.md rule 5). The comparison always holds the no-response run and the closest-flames rule beside
  the AI commanders (a test checks both), and `compare.finding` says that over the 60 test fires the best one only does about
  as well as that rule (from `docs/FINAL_MODELS.md`). An RL number
  appears only next to its baselines (rule 2).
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
their square frame (80 px). Photos supplied by the team on 2026-10-22 (Antonios' replaced 2026-12-24). To replace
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
   npm run cf:deploy         # builds, then uploads; prints https://backburn-site.<subdomain>.workers.dev
   ```
3. **Automatic deploys from GitHub**: Cloudflare dashboard → My Profile → API Tokens → Create Token → template
   **"Edit Cloudflare Workers"** → limit it to your account → leave **Client IP Address Filtering** empty (GitHub's
   runners use changing IPs; a filtered token fails with `code: 9109`) → create. In GitHub: repository → Settings → Secrets and
   variables → Actions → add `CLOUDFLARE_API_TOKEN` (the token) and `CLOUDFLARE_ACCOUNT_ID`. From then on
   (`deploy-site.yml`):
   - every **PR into `main`** that touches `site/` gets its own **preview** at
     `https://pr-<number>-backburn-site.<subdomain>.workers.dev`, linked in a PR comment and refreshed on every push;
     the live site does not change;
   - every **merge into `main`** deploys to **production** (`https://backburn-site.<subdomain>.workers.dev`);
   - Actions → Deploy site → Run workflow deploys production by hand.
   A refused upload turns the "Deploy" / "Upload preview" step red (the workflow runs bash with pipefail); the
   Cloudflare error is at the end of that step's log.
   The first upload must be a production deploy (step 2 or a manual run): previews can only be added to a Worker that
   exists.
4. **Own domain** (optional): Cloudflare dashboard → Workers & Pages → `backburn-site` → Settings → Domains &
   Routes → Add → Custom domain (the domain must be on the same Cloudflare account).

### What gets uploaded
`npm run cf:deploy` = `npm run build` (type check, `vite build` → `build/client`, the viewer → `build/client/simulator`,
`tsc` → `build/server`) then
`wrangler deploy`, which bundles `worker/index.ts` (+ `shared/`) and uploads it with the files of `build/client`,
including `_headers`. Only changed files are uploaded. `build/server` (Express) is not used on Cloudflare.

### Settings in `wrangler.jsonc`
| Key | Value | Why |
|---|---|---|
| `name` | `backburn-site` | the Worker's name and the first part of its `workers.dev` URL |
| `main` | `worker/index.ts` | the Worker code (the API) |
| `compatibility_date` | `2026-10-01` | pins the Workers runtime behaviour; move forward on purpose and re-test |
| `assets.directory` | `./build/client` | what `vite build` produced |
| `assets.not_found_handling` | `single-page-application` | unknown paths get `index.html` |
| `assets.run_worker_first` | `["/api/*"]` | only API calls run the Worker; every other request is a static file |
| `workers_dev` · `preview_urls` | `true` · `true` | the `workers.dev` address, and one URL per preview version (`<alias>-backburn-site…`) |
| `observability.enabled` | `true` | request logs in the dashboard (Workers → `backburn-site` → Logs) |

### Roll back
Cloudflare dashboard → Workers & Pages → `backburn-site` → Deployments → pick an earlier version → Rollback. Or
revert the commit on `main`; the deploy workflow then publishes the reverted site.

### Other hosts
Any Node ≥ 22 host also works without Cloudflare: `npm ci && npm run build && npm start`, with `PORT` set by the host.

## Common tasks
- **Change a number or sentence:** edit `shared/content.ts`, bump `updated`, review the search tags (`/site-seo`,
  `npm run seo:accept`), `npm test`. (Skill `/site-dev`.)
- **Change what search results show:** `content.seo` in `shared/content.ts` (site), `sitePage` / `demoPage` in the
  viewer's and Lookout's `vite.config.ts`; then `npm run seo:accept`, `npm run build` and look at
  `build/client/index.html`. The Site workflow's smoke test looks for the headline: change it there too.
- **Add a result:** only next to its baselines, same set and seeds; keep `compare.finding` true (rules 2 and 5).
- **Add a section:** a file in `client/src/sections/`, render it in `App.tsx`, add its `id` to `NAV` in `components/ui.tsx`.
- **Add an API route:** a branch in `handleApi()` (`shared/api.ts`) + a test; both Express and the Worker get it.
- **Change a security header:** `SECURITY_HEADERS` in `shared/api.ts` and `client/public/_headers` together.
- **Refresh the pictures after a viewer change:** `npm run build`, `PORT=3001 npm start`, then in `web/`:
  `node scripts/site-shots.mjs <out-dir>` (copy `hero-map.jpg` + `viewer-*.jpg` to `client/public/images/`, the page shots
  to `docs/figures/screens/`) and `node scripts/site-hero-video.mjs <out-dir>` (`hero-fire.webm` to `client/public/video/`).
  The comparison pictures come from `/simulator/?quality=high&paused=1&view=top&run=<id>&t=<minute the replay ends>` at
  1720 × 1240 (device scale 2), everything but the canvas hidden, cut to x 400, y 320, 800 × 500; `simulator-brain` is
  `docs/figures/screens/brain-decision.jpg`, `simulator-console` is `viewer-live.jpg` and `lookout` is `/lookout/` at
  1440 × 900 (scale 1.25) cut to its panels. Save each as AVIF at 800 and 1600 px wide (Pillow, quality 48 to 55).
  Both scripts click the viewer's own controls (the console's Layers section, the "Sectors" switch), so a renamed
  control breaks them; fixed for the V6 HUD on 2026-11-17. Last refreshed 2026-11-17 from the V6b viewer.

## Troubleshooting
| Symptom | Cause and fix |
|---|---|
| Page says "The page content could not be loaded" | the API is not running: use `npm run dev` (not `npx vite` alone), or `npm start` after a build |
| `npm start` shows only JSON 404s | no build yet: `npm run build` first (the server serves `build/client` only when it exists) |
| `wrangler deploy` says "not authenticated" | run `npx wrangler login`, or set `CLOUDFLARE_API_TOKEN` + `CLOUDFLARE_ACCOUNT_ID` |
| Deploy workflow green but nothing deployed | the secrets are missing (or the PR comes from a fork); the run shows a notice saying so |
| Preview job fails on the first PR | the Worker does not exist yet: deploy production once (merge, manual run or `npm run cf:deploy`) |
| No preview link on the PR | the upload worked but no URL was printed: check that preview URLs are on (Workers → `backburn-site` → Settings → Domains & Routes); the run summary still names the version |
| Fonts or images blocked in the browser console | something loads from another origin; the CSP allows only this site's own files |
| `npm ci` warns about esbuild / workerd install scripts | npm's `allow-scripts` notice; the binaries still come from their platform packages, the build works |
