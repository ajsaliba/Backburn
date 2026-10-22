/**
 * The Cloudflare Worker: the production version of the site's server (configuration in wrangler.jsonc).
 *
 * Cloudflare serves the built page (build/client) itself from its edge network; this Worker only runs for /api/*
 * ("run_worker_first" in wrangler.jsonc) and answers through the same shared/api.ts as the Express server.
 * Security headers for the static files come from client/public/_headers.
 */
import { handleApi, SECURITY_HEADERS } from "../shared/api";

interface Env {
  /** The static files of build/client, bound by the "assets" block in wrangler.jsonc. */
  ASSETS: Fetcher;
}

export default {
  async fetch(request: Request, env: Env): Promise<Response> {
    const url = new URL(request.url);
    if (url.pathname === "/api" || url.pathname.startsWith("/api/")) {
      const result = handleApi(request.method, url.pathname);
      const headers = new Headers({ ...SECURITY_HEADERS, "Content-Type": "application/json; charset=utf-8" });
      if (result.cacheControl) headers.set("Cache-Control", result.cacheControl);
      return new Response(JSON.stringify(result.body), { status: result.status, headers });
    }
    // Not reached in production (only /api/* runs the Worker first), but keeps `wrangler dev` complete.
    return env.ASSETS.fetch(request);
  },
} satisfies ExportedHandler<Env>;
