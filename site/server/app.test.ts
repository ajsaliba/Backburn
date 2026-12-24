/**
 * API and content tests, run with Node's built-in test runner (`npm test`): no test framework to install or explain.
 * Each test starts the app on a random free port and calls it with fetch, like the browser does.
 */
import assert from "node:assert/strict";
import { existsSync, mkdirSync, mkdtempSync, readFileSync, writeFileSync } from "node:fs";
import type { AddressInfo } from "node:net";
import { tmpdir } from "node:os";
import path from "node:path";
import { test } from "node:test";
import { fileURLToPath } from "node:url";
import { createApp, RATE_LIMIT_PER_MINUTE } from "./app.js";
import { SECURITY_HEADERS } from "../shared/api.js";
import { content } from "../shared/content.js";
import { seoProblems } from "../scripts/seo.js";
import worker from "../worker/index.js";

/** Start the app, run `fn` against its base URL, always close the server. */
async function withServer(clientDir: string, fn: (base: string) => Promise<void>): Promise<void> {
  const server = createApp(clientDir).listen(0);
  await new Promise<void>((resolve) => server.once("listening", resolve));
  const { port } = server.address() as AddressInfo;
  try {
    await fn(`http://127.0.0.1:${port}`);
  } finally {
    server.close();
  }
}

const siteRoot = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const noClient = path.join(tmpdir(), "no-client-build"); // a folder without index.html → API only

test("GET /api/health answers ok", async () => {
  await withServer(noClient, async (base) => {
    const res = await fetch(`${base}/api/health`);
    assert.equal(res.status, 200);
    assert.deepEqual(await res.json(), { status: "ok", updated: content.updated });
  });
});

test("GET /api/content returns the shared content object", async () => {
  await withServer(noClient, async (base) => {
    const res = await fetch(`${base}/api/content`);
    assert.equal(res.status, 200);
    assert.equal(res.headers.get("x-content-type-options"), "nosniff");
    assert.equal(res.headers.get("x-powered-by"), null);
    assert.deepEqual(await res.json(), JSON.parse(JSON.stringify(content)));
  });
});

test("unknown API paths are a JSON 404, not the page", async () => {
  await withServer(noClient, async (base) => {
    const res = await fetch(`${base}/api/nothing-here`);
    assert.equal(res.status, 404);
    assert.deepEqual(await res.json(), { error: "Not found" });
  });
});

test("any other path serves the built page", async () => {
  const dir = mkdtempSync(path.join(tmpdir(), "site-client-"));
  writeFileSync(path.join(dir, "index.html"), "<!doctype html><title>test page</title>");
  await withServer(dir, async (base) => {
    for (const p of ["/", "/some/deep/link"]) {
      const res = await fetch(`${base}${p}`);
      assert.equal(res.status, 200, p);
      assert.match(await res.text(), /test page/);
    }
  });
});

test("the viewer copy is served at /simulator/, and /simulator redirects there", async () => {
  // build:viewer puts the 3D viewer in build/client/simulator; relative asset and data paths need the trailing slash.
  const dir = mkdtempSync(path.join(tmpdir(), "site-client-"));
  writeFileSync(path.join(dir, "index.html"), "<!doctype html><title>test page</title>");
  mkdirSync(path.join(dir, "simulator"));
  writeFileSync(path.join(dir, "simulator", "index.html"), "<!doctype html><title>viewer page</title>");
  await withServer(dir, async (base) => {
    const res = await fetch(`${base}/simulator/`);
    assert.equal(res.status, 200);
    assert.match(await res.text(), /viewer page/);
    assert.equal(res.headers.get("x-content-type-options"), "nosniff");
    const bare = await fetch(`${base}/simulator`, { redirect: "manual" });
    assert.equal(bare.status, 301);
    assert.equal(bare.headers.get("location"), "/simulator/");
  });
});

test("the LOOKOUT demo is served at /lookout/, and every Lookout button points there", async () => {
  // build:lookout puts the fleet console's demo build in build/client/lookout (D253).
  assert.equal(content.project.lookout, "/lookout/");
  const dir = mkdtempSync(path.join(tmpdir(), "site-client-"));
  writeFileSync(path.join(dir, "index.html"), "<!doctype html><title>test page</title>");
  mkdirSync(path.join(dir, "lookout"));
  writeFileSync(path.join(dir, "lookout", "index.html"), "<!doctype html><title>lookout page</title>");
  await withServer(dir, async (base) => {
    const res = await fetch(`${base}/lookout/`);
    assert.equal(res.status, 200);
    assert.match(await res.text(), /lookout page/);
    const bare = await fetch(`${base}/lookout`, { redirect: "manual" });
    assert.equal(bare.status, 301);
    assert.equal(bare.headers.get("location"), "/lookout/");
  });
});

test("the ARD manifest in /.well-known is served, not replaced by the page (D261)", async () => {
  const dir = mkdtempSync(path.join(tmpdir(), "site-client-"));
  writeFileSync(path.join(dir, "index.html"), "<!doctype html><title>test page</title>");
  mkdirSync(path.join(dir, ".well-known"));
  writeFileSync(path.join(dir, ".well-known", "ard.json"), '{"entries":[]}');
  await withServer(dir, async (base) => {
    const res = await fetch(`${base}/.well-known/ard.json`);
    assert.equal(res.status, 200);
    assert.deepEqual(await res.json(), { entries: [] });
  });
});

test("one address is rate-limited after RATE_LIMIT_PER_MINUTE requests (D263)", async () => {
  await withServer(noClient, async (base) => {
    for (let i = 0; i < RATE_LIMIT_PER_MINUTE; i++) {
      const res = await fetch(`${base}/api/health`);
      assert.equal(res.status, 200, `request ${i + 1}`);
    }
    const over = await fetch(`${base}/api/health`);
    assert.equal(over.status, 429);
  });
});

test("the comparison matches the recorded episodes it links to", () => {
  // The site links straight into recorded episodes (D97) and quotes their figures: a renamed run or a wrong number must
  // fail here, not in front of visitors.
  const runs = JSON.parse(readFileSync(path.join(siteRoot, "../web/public/data/runs/index.json"), "utf8")) as {
    id: string;
    metrics: { burned_ha: number; fire_out: boolean; minutes: number };
  }[];
  const { responses } = content.compare;
  assert.equal(responses.length, 4);
  for (const r of responses) {
    const run = runs.find((x) => x.id === r.run);
    assert.ok(run, `${r.name}: run ${r.run} not in web/public/data/runs/index.json`);
    assert.equal(r.burnedHa, Number(run.metrics.burned_ha.toFixed(1)), `${r.name}: burned area`);
    assert.equal(r.outAfterMin, run.metrics.fire_out ? run.metrics.minutes : null, `${r.name}: time to fire out`);
    for (const width of [800, 1600]) {
      const file = `${r.image}-${width}.avif`;
      assert.ok(existsSync(path.join(siteRoot, "client/public", file)), file);
    }
  }
  // Results never stand without baselines (hard rule 2): the no-response run and a dispatch rule are in the comparison.
  assert.ok(responses.some((r) => r.run.includes("_do_nothing_")) && responses.some((r) => r.run.includes("_nearest_")));
});

test("only GET and HEAD are allowed on the API", async () => {
  await withServer(noClient, async (base) => {
    const res = await fetch(`${base}/api/content`, { method: "POST" });
    assert.equal(res.status, 405);
  });
});

test("the Cloudflare Worker answers the API exactly like Express", async () => {
  const assets = { fetch: async () => new Response("static file") }; // stands in for Cloudflare's static files
  const env = { ASSETS: assets } as unknown as Parameters<typeof worker.fetch>[1];
  await withServer(noClient, async (base) => {
    for (const p of ["/api/health", "/api/content", "/api/nothing-here"]) {
      const fromWorker = await worker.fetch(new Request(`https://site.example${p}`), env);
      const fromExpress = await fetch(`${base}${p}`);
      assert.equal(fromWorker.status, fromExpress.status, p);
      assert.deepEqual(await fromWorker.json(), await fromExpress.json(), p);
      assert.equal(fromWorker.headers.get("content-security-policy"), SECURITY_HEADERS["Content-Security-Policy"], p);
    }
  });
  const page = await worker.fetch(new Request("https://site.example/"), env);
  assert.equal(await page.text(), "static file"); // non-API paths go to the static files
});

test("client/public/_headers repeats every security header for Cloudflare's static files", () => {
  const file = readFileSync(path.join(siteRoot, "client/public/_headers"), "utf-8");
  for (const [name, value] of Object.entries(SECURITY_HEADERS)) {
    assert.ok(file.includes(`  ${name}: ${value}\n`), name);
  }
});

test("the fixed sections keep their shape", () => {
  assert.deepEqual(content.approach.map((l) => l.title), ["Terrain", "Fire", "Units", "Commander", "Evaluation"]);
  assert.match(content.updated, /^\d{4}-\d{2}-\d{2}$/);
});

test("the search tags fit the page and were reviewed after its last change (D260, D267)", () => {
  // The rules and the review live in scripts/seo.ts (skill /site-seo). To fix: `npm run seo:check`, update content.seo if
  // the page now says something else, then `npm run seo:accept`.
  assert.deepEqual(seoProblems(), []);
});

test("every social link is a full address on its own network", () => {
  const host = { Instagram: "www.instagram.com", LinkedIn: "www.linkedin.com", GitHub: "github.com", X: "x.com", TikTok: "www.tiktok.com" };
  assert.deepEqual(content.project.social.map((s) => s.name), Object.keys(host));
  for (const s of content.project.social) if (s.href) assert.equal(new URL(s.href).host, host[s.name], s.name);
  for (const p of content.credits.people) assert.match(p.linkedin, /^https:\/\/www\.linkedin\.com\/in\/[^/]+\/$/);
});

test("both authors are credited", () => {
  const names = content.credits.people.map((p) => p.name);
  assert.deepEqual(names, ["Antonios Saliba", "Charbel Chaaya"]);
  for (const name of names) assert.ok(content.credits.body.includes(name), name);
  // Every portrait the page links to must exist in client/public (a typo would show a broken image).
  for (const p of content.credits.people) {
    assert.ok(existsSync(path.join(siteRoot, "client/public", p.photo)), p.photo);
  }
});

test("the site does not present itself as a university course project", () => {
  // Team request 2026-10-22: no course code, university, semester or instructor anywhere on the site.
  const text = JSON.stringify(content);
  for (const word of [/COE\s?550/i, /\bcourse\b/i, /universit/i, /\bLAU\b/, /Fall 2026/i, /instructor/i, /Trad\b/]) {
    assert.doesNotMatch(text, word);
  }
});
