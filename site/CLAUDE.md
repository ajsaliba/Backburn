# site/: the project website (React + Tailwind page, Express server)

Descriptive one-page site about the project, not a simulator (`docs/how-site-works.md`, decision D83). Use `/site-dev`.

- **Text and numbers live only in `shared/content.ts`.** Copy them from `PROJECT.md` / `README.md`, never invent or
  round differently. Bump `content.updated` when you change them.
- Never show an RL result without its baselines next to it, and keep the "Where RL stands" note true (CLAUDE.md rules 2, 5).
- Look follows claude.com (ivory, ink, beige panels, serif headings, clay accent); details in `docs/how-site-works.md`.
  Borrow the style only, never Claude/Anthropic names, logos or fonts.
- Never mention the course, university, semester or instructor, in text or in images. Credit Antonios Saliba and
  Charbel Chaaya (Team section + footer). Tests check both.
- Colours via the tokens in `client/src/index.css` (`bg-surface`, `text-muted`, `border-line`, `text-accent`…), never
  raw hex in components, so dark mode keeps working.
- Mobile first: check 375 px wide and 1280 px wide before calling a layout change done. No horizontal page scroll.
- Side-by-side cards/points use subgrid alignment (`<Card rows={n}>`, `<Point rows>`): titles and bodies level across a row.
- No external URLs for fonts, scripts or images (fonts come from `@fontsource-variable/*`): the CSP in `server/app.ts` is `default-src 'self'`.
- Exact versions in `package.json` (no `^`), same pins as `web/` where both use a package (React, Vite, Tailwind, TS).
- API behaviour only in `shared/api.ts` (used by Express `server/` and the Cloudflare Worker `worker/`); header changes
  also in `client/public/_headers`. Tests compare both servers.
- Production is Cloudflare Workers (`wrangler.jsonc`, `deploy-site.yml`). Don't deploy without the humans asking.
- Checks: `npm run typecheck`, `npm test`, `npm run build`, `npm run cf:check` (CI: `.github/workflows/site.yml`).
