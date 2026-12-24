---
name: site-dev
description: Work on the product website in site/ — React + TypeScript + Tailwind page (Vite) served by a Node.js + Express server with a small JSON API (/api/health, /api/content), deployed on Cloudflare Workers (wrangler.jsonc, worker/, deploy-site.yml). Use when updating what the site says (product text, comparison, questions, team), changing its layout or style, its server or Worker, tests, the site workflows, or deploying it.
---

# Project site development

Read `site/CLAUDE.md` (rules) and `docs/how-site-works.md` (structure) first. The site presents Backburn as a **product** in
plain words (D267; technical detail stays in the repository, Problem / Approach / Team text changes only when asked) and
publishes the 3D viewer from `web/` at `/simulator/` (D97, `npm run build:viewer`); it never runs the Python simulator.
Changes to the viewer itself: skill `/viewer-dev`.

## Commands (in `site/`)
- `npm ci` once · `npm run dev` → page http://localhost:5174 (Vite) + API :3001 (Express via tsx watch)
- `npm run typecheck` · `npm test` (Node test runner: endpoints + content consistency) · `npm run build` · `npm start`

## Updating the content (the most common task)
1. Find the fact in its source of truth: `PROJECT.md` (spec, roadmap §13, decisions §16), `README.md` (current
   versions, baseline table), `docs/releases/LATEST`.
2. Edit only `site/shared/content.ts`; copy wording and numbers exactly (same CIs, same rounding). Bump `updated`. Plain words, no em dashes.
3. Results: an AI commander appears only next to the baselines on the same fire (CLAUDE.md rule 2), and `compare.finding`
   says what the full test showed, also when the AI does not win (rule 5).
4. Load `/site-seo`: review the search tags against the new text, `npm run seo:accept`.
5. `npm test && npm run build`.

## Changing the layout or style
- The look is the simulator's colours in a large, spacious layout (D132, D143; tokens in `client/src/index.css`, rules in
  `docs/how-site-works.md`). Square corners, centred `Statement`s, `SplitHeading` + `Photo` in the product sections, `Panels` + `Cell`
  columns. No small label above a headline.
- No course, university, semester or instructor anywhere (text or images); keep the credits to Antonios Saliba and
  Charbel Chaaya. `npm test` checks both.
- One section = one file in `client/src/sections/`; shared pieces in `components/ui.tsx`. Add a nav entry in
  `components/ui.tsx` (`NAV`) when a section gets an `id` people should jump to.
- Motion: new elements get `data-reveal` (or sit in `Panels`), never a second entrance inside one that already has it; rules
  in `docs/how-site-works.md`. The hero clip comes from `node scripts/site-hero-video.mjs <out-dir>` in `web/`.
- Colours only through the tokens in `client/src/index.css`; night and day mode must both stay readable.
- Look at it at **375 px and 1280 px** wide: `npm run build && npm start`, then a Playwright screenshot
  (`node scripts/site-shots.mjs <out-dir>` in `web/`), night and day.
- Images: resized copies in `client/public/images/` (≤ 1600 px, JPEG ~q78); the originals stay in `docs/figures/`.
- Team pictures: `client/public/images/team/<name>.jpg`, 480 × 480 square centred on the face (shown in a square frame),
  same head size in both; path in `content.credits.people[].photo`. Never guess who is in a photo: ask.
- Cells or points side by side: give them `rows={n}` (`aligned(n)`) so titles and bodies line up across the row.

## Deploying (Cloudflare Workers)
- `npm run cf:check` = dry run (no account); `npm run cf:dev` = real Workers runtime locally on :8787;
  `npm run cf:deploy` = build + deploy (needs `npx wrangler login` or `CLOUDFLARE_API_TOKEN` + `CLOUDFLARE_ACCOUNT_ID`).
- `npm run cf:preview -- <alias>` = preview version at `https://<alias>-backburn-site.<subdomain>.workers.dev`.
- From GitHub (`.github/workflows/deploy-site.yml`, skips until the secrets exist): every PR into `main` touching `site/`
  gets a preview (`pr-<n>`, link commented on the PR); every merge into `main` deploys production.
- Never deploy on your own initiative: deploying publishes the site. Ask the human first.
- Setup, settings and rollback: `docs/how-site-works.md`, "Deploying to Cloudflare".

## Changing the server
- API behaviour lives in `shared/api.ts` (`handleApi`, `SECURITY_HEADERS`), used by both `server/app.ts` (Express)
  and `worker/index.ts` (Cloudflare). Never put API logic in only one of them; a test compares their answers.
- A header change goes in `SECURITY_HEADERS` **and** `client/public/_headers` (test-checked).
- Routes in `server/app.ts` (`createApp`), each with a test in `server/app.test.ts`. API paths start with `/api`.
- A new external resource (font, CDN, analytics) also needs the Content-Security-Policy header in `securityHeaders`.

## Before the PR
- `docs/how-site-works.md` updated if structure or rules changed (the PR check warns otherwise).
- A new dependency or a version change: exact pin, a `proposed` row in `PROJECT.md` §16 (rule 7).
- CI: `.github/workflows/site.yml` must pass; `security.yml` audits `site/package-lock.json`.
