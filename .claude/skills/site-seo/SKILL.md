---
name: site-seo
description: Keep the website's search tags in step with its content. Use after any change to the text of the site (site/shared/content.ts), a new or removed section or page, a renamed product term, or when the SEO check, the seo_gate hook or the "search tags" test fails; also when the user asks about Google, titles, descriptions or link previews.
---

# Site SEO

Search engines show what `content.seo` says. When the page changes and the tags do not, the search result describes a
page that no longer exists. A check and a hook make sure someone looks at the tags after every text change.

## What runs
- `npm run seo:check` (in `site/`): the fixed rules below, and whether the tags were reviewed since the page text changed.
- `npm run seo:accept`: records the review in `site/shared/seo-review.json` (a hash of all page text except `seo` and `updated`).
- `npm test` runs the same check, so CI fails on an unreviewed change.
- The Stop hook `.claude/hooks/seo_gate.py` runs it before Claude ends a turn, when the branch changed the site's text. It
  sees the folder the session was opened in: in another worktree, run `seo:check` yourself.

## Steps
1. Read the changed text, then `seo` in `site/shared/content.ts`. Ask: would someone who clicks this result find what it promises?
2. If not, change what is wrong:
   - `phrase`: what the product is, in words people type. One phrase for the page. It must be in the title, the
     description and the headline (`project.title`). Change it only if the product itself is described differently.
   - `title`: starts with "Backburn", at most 60 characters.
   - `description`: 70 to 160 characters, plain sentences, says what the visitor can do. No claim the page does not make.
   - `keywords`: only terms the page uses. `image` / `imageAlt`: still show the product as it looks now.
3. Set `updated` to today: it is the date in the sitemap and at the foot of the page.
4. New page or changed address: also `site/scripts/prerender.mjs` (sitemap, robots, llms.txt, structured data) and that page's own
   tags (`sitePage` in `web/vite.config.ts`, `demoPage` in `fleet-ui/vite.config.ts`).
5. `npm run seo:accept`, `npm test`, `npm run build`, then look at `<head>` in `site/build/client/index.html`: one `<h1>`,
   one canonical link, valid JSON-LD.
6. If the headline changed, change the headline the smoke test looks for in `.github/workflows/site.yml`.
7. After the merge, ask the user to request indexing of the changed page in Google Search Console (only the owner can).

## Never
- Accept without reading: the check only knows that the text changed, not whether the tags are right.
- Remove `googleSiteVerification`: Search Console would lose the site.
- Repeat keywords, add hidden text, or promise a ranking. Being indexed and ranking well are different things.
