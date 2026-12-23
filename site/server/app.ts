/**
 * The Express app (Node.js): the site's JSON API plus the built React page. Used for local development, `npm start`
 * and any Node host. The production deployment on Cloudflare uses worker/index.ts instead; both answer the API through
 * the same shared/api.ts, so they behave the same.
 *
 * Kept separate from index.ts (which only calls listen) so the tests can start the app on a random port.
 *
 *   /api/*          → handleApi() from shared/api.ts (health, content, JSON 404/405)
 *   /simulator/     → the 3D viewer copy in build/client/simulator (`npm run build:viewer`, D97)
 *   /lookout/       → the LOOKOUT demo in build/client/lookout (`npm run build:lookout`, D253)
 *   everything else → the built page from build/client (only when it exists, i.e. after `npm run build`)
 */
import express, { type Express } from "express";
import { rateLimit } from "express-rate-limit";
import { existsSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { handleApi, SECURITY_HEADERS } from "../shared/api.js";

const here = path.dirname(fileURLToPath(import.meta.url));

/**
 * Requests one address may make per minute (D263). Every response reads the disk (the page, the viewer's files), so a
 * client looping on the server could keep it busy (CodeQL js/missing-rate-limiting). One visit to the 3D viewer loads
 * ~100 files (textures, models, episodes), so the cap sits well above a real visitor. Production on Cloudflare has its
 * own protection; this covers `npm start` and any Node host.
 */
export const RATE_LIMIT_PER_MINUTE = 600;

/**
 * Where `vite build` writes the page: site/build/client. The server runs either compiled from site/build/server
 * (`npm start`) or from source in site/server (`tsx`), so the relative path differs. (site/client holds the Vite
 * *source*, never serve that.)
 */
export function defaultClientDir(): string {
  const runningFromBuild = path.basename(path.dirname(here)) === "build";
  return path.resolve(here, runningFromBuild ? "../client" : "../build/client");
}

export function createApp(clientDir: string = defaultClientDir()): Express {
  const app = express();
  app.disable("x-powered-by"); // don't advertise the framework
  app.use((_req, res, next) => {
    res.set(SECURITY_HEADERS);
    next();
  });
  // Before every route: over the cap an address gets 429 Too Many Requests until its minute is over.
  app.use(rateLimit({ windowMs: 60_000, limit: RATE_LIMIT_PER_MINUTE, standardHeaders: "draft-8", legacyHeaders: false }));

  app.use("/api", (req, res) => {
    const result = handleApi(req.method, req.baseUrl + req.path);
    if (result.cacheControl) res.set("Cache-Control", result.cacheControl);
    res.status(result.status).json(result.body);
  });

  // The page. Vite puts a content hash in asset file names, so those can be cached for a long time.
  if (existsSync(path.join(clientDir, "index.html"))) {
    app.use("/assets", express.static(path.join(clientDir, "assets"), { immutable: true, maxAge: "1y" }));
    // The 3D viewer published with the site (D97, `npm run build:viewer`): its own hashed assets, same rule.
    app.use("/simulator/assets", express.static(path.join(clientDir, "simulator", "assets"), { immutable: true, maxAge: "1y" }));
    // The LOOKOUT demo (D253, `npm run build:lookout`): same rule for its hashed assets.
    app.use("/lookout/assets", express.static(path.join(clientDir, "lookout", "assets"), { immutable: true, maxAge: "1y" }));
    // The ARD manifest for AI agents (D261, written by scripts/prerender.mjs). express.static skips folders whose name
    // starts with a dot, so this one is served on its own.
    app.use("/.well-known", express.static(path.join(clientDir, ".well-known"), { dotfiles: "allow" }));
    app.use(express.static(clientDir));
    // One page: any other path gets index.html, so a shared link like /#evaluation always loads.
    app.use((_req, res) => {
      res.sendFile(path.join(clientDir, "index.html"));
    });
  }

  return app;
}
