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

test("every live-viewer link opens an episode the viewer has", () => {
  // The site links straight into recorded episodes (D97); a renamed or removed run must fail here, not for visitors.
  const runs = JSON.parse(readFileSync(path.join(siteRoot, "../web/public/data/runs/index.json"), "utf8")) as { id: string }[];
  const ids = new Set(runs.map((r) => r.id));
  const live = content.simulator.live;
  assert.equal(live.href, "/simulator/");
  assert.ok(live.episodes.length > 0);
  for (const e of live.episodes) {
    const url = new URL(e.href, "http://site");
    assert.equal(url.pathname, "/simulator/", e.href);
    assert.ok(ids.has(url.searchParams.get("run") ?? ""), `${e.label}: run ${url.searchParams.get("run")} not in web/public/data/runs/index.json`);
  }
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

test("content numbers stay consistent with each other", () => {
  // The results table must have one cell per header column.
  for (const row of content.evaluation.results) {
    assert.equal(row.cells.length, content.evaluation.resultsHeader.length, row.cells[0]);
  }
  // Six baselines in PROJECT.md §7, five pipeline steps, the four unit types of the contract.
  assert.equal(content.evaluation.baselines.length, 6);
  assert.equal(content.pipeline.length, 5);
  assert.deepEqual(content.simulator.units.map((u) => u.name), ["Helicopter", "Engine crew", "Hand crew", "Drone"]);
  // At most one milestone is in progress (none once the project is finished).
  assert.ok(content.roadmap.filter((m) => m.status === "current").length <= 1);
  assert.match(content.updated, /^\d{4}-\d{2}-\d{2}$/);
});

test("the search and sharing tags fit what search engines show (D260)", () => {
  const seo = content.seo;
  // Google cuts titles at about 60 characters and descriptions at about 160 in its results.
  assert.ok(seo.title.length <= 60, `title is ${seo.title.length} characters`);
  assert.ok(seo.description.length >= 70 && seo.description.length <= 160, `description is ${seo.description.length} characters`);
  assert.ok(seo.title.startsWith("Backburn"), "the title starts with the project name");
  // The canonical address and sitemap are built as `${url}/...`: https, no trailing slash.
  assert.match(seo.url, /^https:\/\/[^/]+$/);
  assert.ok(existsSync(path.join(siteRoot, "client/public", seo.image)), seo.image);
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
