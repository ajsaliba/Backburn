import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
// Self-hosted font (bundled by Vite into build/client/assets, no font CDN).
import "@fontsource-variable/inter";
import App from "./App";
import "./index.css";
import { currentTheme } from "./theme";

// Before the first render, so a visitor in day mode doesn't see the page repaint.
document.documentElement.dataset.theme = currentTheme();

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <App />
  </StrictMode>,
);
