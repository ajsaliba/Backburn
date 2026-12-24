/**
 * Keeps the search tags in step with the page (D267, skill /site-seo).
 *
 *   npm run seo:check    list what is wrong (exit code 1 if anything is)
 *   npm run seo:accept   record that content.seo was reviewed against the page as it is now
 *
 * Two kinds of check: fixed rules (lengths, the search phrase in title, description and headline), and a review stamp. The
 * stamp is a hash of everything the page says except the search tags. When the text changes, the hash no longer matches
 * shared/seo-review.json and the check fails until someone has looked at the tags again and accepted them.
 * Run by server/app.test.ts (so CI fails too) and by Claude's Stop hook (.claude/hooks/seo_gate.py).
 */
import { createHash } from "node:crypto";
import { existsSync, readFileSync, writeFileSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { content } from "../shared/content.js";

const site = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const REVIEW_FILE = path.join(site, "shared/seo-review.json");

/** A short fingerprint of the page's text, without the search tags and the date. */
function pageHash(): string {
  const { seo: _seo, updated: _updated, ...page } = content;
  return createHash("sha256").update(JSON.stringify(page)).digest("hex").slice(0, 16);
}

/** Problems with the tags themselves. */
function tagProblems(): string[] {
  const { seo, project } = content;
  const problems: string[] = [];
  const need = (ok: boolean, text: string) => void (ok || problems.push(text));
  // Google cuts titles at about 60 characters and descriptions at about 160 in its results.
  need(seo.title.length <= 60, `title is ${seo.title.length} characters (at most 60)`);
  need(seo.title.startsWith("Backburn"), "title must start with the product name");
  need(seo.description.length >= 70 && seo.description.length <= 160, `description is ${seo.description.length} characters (70 to 160)`);
  for (const [name, text] of [["title", seo.title], ["description", seo.description], ["headline (project.title)", project.title]]) {
    need(text.toLowerCase().includes(seo.phrase.toLowerCase()), `${name} does not contain the search phrase "${seo.phrase}"`);
  }
  // The canonical address and sitemap are built as `${url}/...`: https, no trailing slash.
  need(/^https:\/\/[^/]+$/.test(seo.url), "url must be https without a trailing slash");
  need(existsSync(path.join(site, "client/public", seo.image)), `sharing picture ${seo.image} does not exist`);
  need(seo.googleSiteVerification.length > 0, "googleSiteVerification is empty: Search Console would lose the site");
  return problems;
}

export function seoProblems(): string[] {
  const problems = tagProblems();
  const review = existsSync(REVIEW_FILE) ? (JSON.parse(readFileSync(REVIEW_FILE, "utf8")) as { page: string }) : null;
  if (review?.page !== pageHash()) {
    problems.push("the page text changed since the search tags were last reviewed: compare content.seo with the page, then run `npm run seo:accept`");
  }
  return problems;
}

/** Only when run as a command, not when the test imports it. */
if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  const accept = process.argv[2] === "accept";
  const problems = accept ? tagProblems() : seoProblems();
  if (accept && problems.length === 0) {
    writeFileSync(REVIEW_FILE, `${JSON.stringify({ page: pageHash(), reviewed: content.updated }, null, 2)}\n`);
  }
  for (const p of problems) console.error(`SEO: ${p}`);
  if (problems.length === 0) console.log(accept ? "SEO review recorded." : "SEO tags match the page.");
  process.exit(problems.length ? 1 : 0);
}
