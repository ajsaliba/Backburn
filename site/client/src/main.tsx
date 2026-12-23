import { StrictMode } from "react";
import { createRoot, hydrateRoot } from "react-dom/client";
// Self-hosted font (bundled by Vite into build/client/assets, no font CDN).
import "@fontsource-variable/inter";
import { content } from "../../shared/content";
import App from "./App";
import "./index.css";
import { currentTheme } from "./theme";

// Before the first render, so a visitor in day mode doesn't see the page repaint.
document.documentElement.dataset.theme = currentTheme();

const root = document.getElementById("root")!;
// The built page already holds the page rendered to HTML (scripts/prerender.mjs, D260): attach to that HTML
// ("hydrate") with the same content, bundled from shared/content.ts. The content is never read back from the page
// itself (D263: CodeQL js/xss-through-dom, text from the DOM must not become links). In development the root is
// empty, so draw the page from scratch and load the content from the API.
const prerendered = root.hasChildNodes();
const initial = prerendered ? content : undefined;
const app = (
  <StrictMode>
    <App initial={initial} />
  </StrictMode>
);
if (prerendered) hydrateRoot(root, app);
else createRoot(root).render(app);
