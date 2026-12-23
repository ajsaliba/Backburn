import { StrictMode } from "react";
import { createRoot, hydrateRoot } from "react-dom/client";
// Self-hosted font (bundled by Vite into build/client/assets, no font CDN).
import "@fontsource-variable/inter";
import type { SiteContent } from "../../shared/content";
import App from "./App";
import "./index.css";
import { currentTheme } from "./theme";

// Before the first render, so a visitor in day mode doesn't see the page repaint.
document.documentElement.dataset.theme = currentTheme();

const root = document.getElementById("root")!;
// The built page carries the content and the page already rendered to HTML (scripts/prerender.mjs, D260): attach to
// that HTML ("hydrate"). In development there is neither, so draw the page from scratch and load the content.
const embedded = document.getElementById("site-content")?.textContent;
const initial = embedded ? (JSON.parse(embedded) as SiteContent) : undefined;
const app = (
  <StrictMode>
    <App initial={initial} />
  </StrictMode>
);
if (initial && root.hasChildNodes()) hydrateRoot(root, app);
else createRoot(root).render(app);
