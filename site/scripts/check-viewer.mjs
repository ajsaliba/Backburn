// Checks the viewer copy that `npm run build:viewer` puts in build/client/simulator (D97), or with the argument
// `lookout` the LOOKOUT demo that `npm run build:lookout` puts in build/client/lookout (D253), against the site's rules:
// - no course, university, semester or instructor words in any file, gzipped episodes included (same words as the
//   test "the site does not present itself as a university course project" in server/app.test.ts);
// - its page loads nothing from other sites (the Content-Security-Policy is `default-src 'self'`).
// Exits with an error listing every problem, so the build fails instead of publishing them.
import { readdirSync, readFileSync, statSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { gunzipSync } from "node:zlib";

const folder = process.argv[2] ?? "simulator"; // simulator | lookout
const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../build/client", folder);
const FORBIDDEN = [/COE\s?550/i, /\bcourse\b/i, /universit/i, /\bLAU\b/, /Fall 2026/i, /instructor/i, /Trad\b/];

function* files(dir) {
  for (const name of readdirSync(dir)) {
    const p = path.join(dir, name);
    if (statSync(p).isDirectory()) yield* files(p);
    else yield p;
  }
}

const problems = [];
let count = 0;
for (const file of files(root)) {
  if (!/\.(html|js|css|json|gz)$/.test(file)) continue;
  count++;
  const bytes = readFileSync(file);
  const text = (file.endsWith(".gz") ? gunzipSync(bytes) : bytes).toString("utf8");
  for (const word of FORBIDDEN) if (word.test(text)) problems.push(`${path.relative(root, file)}: matches ${word}`);
}
const html = readFileSync(path.join(root, "index.html"), "utf8");
// Tags that make the browser download something. A canonical link and a plain <a> link name an address without
// loading it (D260), so they may point at the site's full URL. Matched in any case (<SCRIPT> too, D263).
for (const tag of html.matchAll(/<(?:script|link|img|iframe|source|video|audio|embed|object)\b[^>]*>/gi)) {
  if (/\brel="(?:canonical|alternate)"/i.test(tag[0])) continue;
  for (const m of tag[0].matchAll(/(?:src|href)="(https?:\/\/[^"]+)"/gi)) problems.push(`index.html loads ${m[1]} (only the site's own files are allowed)`);
}

if (problems.length) {
  console.error(`${folder} copy breaks the site rules:\n  ${problems.join("\n  ")}`);
  process.exit(1);
}
console.log(`${folder} copy OK: ${count} files in build/client/${folder}, no course words, no external resources.`);
