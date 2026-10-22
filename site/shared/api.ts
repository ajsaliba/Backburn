/**
 * The site's API rules, written once and used by BOTH servers:
 *   - server/app.ts   (Express on Node: local development, `npm start`, any Node host)
 *   - worker/index.ts (Cloudflare Worker: the production deployment)
 * Keeping the rules here means the two can never answer differently.
 */
import { content } from "./content.js";

/**
 * Standard security headers on every response. The Content-Security-Policy allows only this site's own files
 * (fonts and images are self-hosted), so a page script can never load code from elsewhere.
 * client/public/_headers repeats these for the static files Cloudflare serves (a test keeps them identical).
 */
export const SECURITY_HEADERS: Record<string, string> = {
  "X-Content-Type-Options": "nosniff",
  "X-Frame-Options": "DENY",
  "Referrer-Policy": "strict-origin-when-cross-origin",
  "Content-Security-Policy":
    "default-src 'self'; img-src 'self' data:; font-src 'self'; style-src 'self' 'unsafe-inline'; script-src 'self'; connect-src 'self'",
};

export interface ApiResult {
  status: number;
  body: unknown;
  cacheControl?: string;
}

/**
 * Answer one API request.
 *   GET /api/health   → 200 { status: "ok", updated }   (health checks)
 *   GET /api/content  → 200 the whole SiteContent object (cached 5 min: the text only changes with a deploy)
 *   other methods     → 405, any other /api path → 404 (both JSON)
 */
export function handleApi(method: string, pathname: string): ApiResult {
  if (method !== "GET" && method !== "HEAD") return { status: 405, body: { error: "Method not allowed" } };
  if (pathname === "/api/health") return { status: 200, body: { status: "ok", updated: content.updated } };
  if (pathname === "/api/content") return { status: 200, body: content, cacheControl: "public, max-age=300" };
  return { status: 404, body: { error: "Not found" } };
}
