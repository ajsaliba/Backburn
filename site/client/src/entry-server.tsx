/**
 * The page rendered to HTML at build time (D260), so search engines and link previews read the full text without
 * running JavaScript, and visitors see the page before the script loads.
 *
 * `vite build --ssr src/entry-server.tsx` compiles this file; scripts/prerender.mjs calls render() and writes the HTML
 * into build/client/index.html. In the browser, main.tsx then "hydrates" that HTML: React attaches its event handlers
 * to the existing elements instead of drawing them again.
 */
import { StrictMode } from "react";
import { renderToString } from "react-dom/server";
import { content } from "../../shared/content";
import App from "./App";
import { HERO_IMAGE } from "./sections/Hero";

export { content, HERO_IMAGE };

/** The whole page as an HTML string, with the same content the API serves. */
export function render(): string {
  return renderToString(
    <StrictMode>
      <App initial={content} />
    </StrictMode>,
  );
}
