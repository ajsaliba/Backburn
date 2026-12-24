# site/: the project website (React + Tailwind page, Express server)

One-page product site (`docs/how-site-works.md`, decisions D83, D267), plus the 3D viewer from `web/`
published at `/simulator/` (D97: `npm run build:viewer`, built with `--mode site`, checked by `scripts/check-viewer.mjs`).
The Python simulator never runs here: the viewer replays recorded episodes. Use `/site-dev`.

- **The page is prerendered at build time (D260)** for search engines: components read `window`, `localStorage` or
  `matchMedia` only inside effects, and use `useBrowserLayoutEffect`, never `useLayoutEffect`. Search title, description
  and social card are `content.seo`; `scripts/prerender.mjs` writes them with robots.txt, sitemap.xml and llms.txt.
- **Plain product words (D267).** Technical detail stays in the repository. The Problem, Approach and Team texts are fixed by
  the team: change them only when asked.
- **After any text change load `/site-seo`**: review `content.seo`, then `npm run seo:accept`. `npm test` and the Stop hook
  `seo_gate.py` fail until then.
- **Text and numbers live only in `shared/content.ts`.** Copy them from `PROJECT.md` / `README.md`, never invent or
  round differently. Bump `content.updated` when you change them.
- Never show an RL result without its baselines next to it, and keep `compare.finding` true (CLAUDE.md rules 2, 5).
- Look: the simulator's colours (V7 "Fireline", D205: char, ash, Nomex yellow for the action, ember only for fire) in a large,
  spacious layout with square corners, thin lines, centred statements (D143) or `SplitHeading`, no small label above a headline, bands over faint
  contour lines (`.topo`); details in `docs/how-site-works.md`.
- One font family: Inter everywhere, `font-mono` included (D206). Never add a second family.
- Motion (D142, D206): CSS and small hooks, no animation library. Reuse `.statement`, `.rule-draw`. One entrance per container, only `opacity`/`transform`, nothing
  hidden outside `html.motion`, reduced motion gets the finished page, anything that keeps moving has a pause button.
- Every new button or link that looks like one gets the class `press` (click animation, D268).
- Social links only in `content.ts`, never a guessed address: `href: null` hides the button (D268).
- Never mention the course, university, semester or instructor, in text or in images. Credit Antonios Saliba and
  Charbel Chaaya (Team section + footer). Tests check both.
- Colours via the tokens in `client/src/index.css` (`bg-surface`, `text-muted`, `border-line`, `text-accent`…), never
  raw hex in components, so night and day mode keep working.
- Mobile first: check 375 px wide and 1280 px wide before calling a layout change done. No horizontal page scroll.
- Side-by-side cells/points use subgrid alignment (`<Cell rows={n}>`, `<Point rows>`): titles and bodies level across a row.
- No external URLs for fonts, scripts or images (fonts come from `@fontsource-variable/*`): the CSP in `server/app.ts` is `default-src 'self'`.
- Exact versions in `package.json` (no `^`), same pins as `web/` where both use a package (React, Vite, Tailwind, TS).
- API behaviour only in `shared/api.ts` (used by Express `server/` and the Cloudflare Worker `worker/`); header changes
  also in `client/public/_headers`. Tests compare both servers.
- Production is Cloudflare Workers (`wrangler.jsonc`, `deploy-site.yml`). Don't deploy without the humans asking.
- The viewer copy obeys the site rules too (no course words, no external resources): change its site look in
  `web/vite.config.ts` (`sitePage`) and `IN_SITE` in `web/src/App.tsx`, never by editing `build/`. The build needs
  `web/`'s dependencies (`npm ci --prefix ../web`). Episode links (`content.compare.responses`) must be real runs with their real figures.
- Checks: `npm run typecheck`, `npm test`, `npm run build`, `npm run cf:check` (CI: `.github/workflows/site.yml`).
