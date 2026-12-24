# SHOWCASE — technical reference

`site/` (Node ≥ 22 · Express 5 · React 18 · Tailwind 4 · Vite 8 · Cloudflare Workers via wrangler) · owner **B** ·
decisions D83 (site), D84 (Cloudflare), D97 (viewer at `/simulator/`), D141–D144 (design) · checked against
`feat/viewer-v1-v6b` on 2026-11-17. Deep dive: [`docs/how-site-works.md`](../../../how-site-works.md), rules in `site/CLAUDE.md`.

## Responsibilities
**Does:** one descriptive page; content API (`/api/content`, `/api/health`); security headers; static hosting of the
built page and the viewer build at `/simulator/`; preview deployments per PR.
**Does not:** run Python or the simulator; store user data.

## Code map
| Path | Role |
|---|---|
| `shared/content.ts` | ALL text and numbers (typed `SiteContent`) |
| `shared/api.ts` | `handleApi` + `SECURITY_HEADERS`, shared by Express and the Worker |
| `server/app.ts` · `server/index.ts` | Express app (local + `npm start`) · listener |
| `worker/index.ts` · `wrangler.jsonc` | Cloudflare Worker (production) · its config |
| `client/src/App.tsx` · `sections/*` · `components/*` | the page: Hero, Problem, Approach, Simulator, Compare, Lookout, Questions, Team |
| `client/public/images/` · `client/public/video/hero-fire.webm` | the viewer pictures and the hero clip, taken from the site's own `/simulator/` build by PANORAMA's `web/scripts/site-shots.mjs` and `site-hero-video.mjs` (refreshed 2026-11-17 from the V6b viewer; demo run ids `…k0…` since the true-north episodes, D171) |

## Interfaces
`GET /api/health`, `GET /api/content` (JSON `SiteContent`), everything else static (SPA mode). Same `handleApi` in both
runtimes, tested to give identical answers.

## Diagrams
```mermaid
flowchart LR
  subgraph DEV["local (npm run dev / npm start)"]
    EX["Express server/app.ts"] --> API1["shared/api.ts handleApi"]
    EX --> ST1["build/client static"]
  end
  subgraph PROD["Cloudflare (production + PR previews)"]
    WK["worker/index.ts"] --> API2["shared/api.ts handleApi"]
    WK --> ST2["static assets + /simulator/ (viewer build)"]
  end
  CT["shared/content.ts"] --> API1
  CT --> API2
```
One API module, two runtimes: Express locally, a Worker in production.

```mermaid
sequenceDiagram
  participant B as Browser
  participant W as Worker / Express
  participant A as handleApi
  B->>W: GET /
  W-->>B: index.html + assets (SPA)
  B->>W: GET /api/content
  W->>A: route
  A-->>W: SiteContent JSON + security headers
  W-->>B: 200 JSON
  B->>W: GET /simulator/
  W-->>B: viewer build (PANORAMA)
```
How one page load is answered.

## Data and state
None at runtime; content compiled in.

## Performance
Static + edge; not on the training path.

## Configuration
`wrangler.jsonc`; GitHub secrets for Cloudflare deploys.

## Tests
`npm test` (API, Worker = Express, headers, content), `npm run typecheck`, `site.yml`, `deploy-site.yml`.

## Change recipe
Text or numbers → `shared/content.ts` only; then review the search tags (`/site-seo`, `site/scripts/seo.ts`); new section → `sections/` + content type; `/site-dev` skill. A viewer
change that alters its look, its controls or the demo run ids → retake the pictures and the clip (`docs/how-site-works.md`,
Common tasks) and check every `/simulator/?run=…` link in `content.ts` and `sections/Hero.tsx` against
`web/public/data/runs/index.json`.

## Known limits and next steps
Cloudflare deploy token IP-filter issue tracked in the project memory (`fix/site-deploy-errors`).
