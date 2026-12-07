import { Profiler, StrictMode } from "react";
import { createRoot } from "react-dom/client";
// Self-hosted fonts, the same as the project website (bundled by Vite, no font CDN; D112).
import "@fontsource-variable/inter";
import "uplot/dist/uPlot.min.css";
import "./index.css";
import App from "./App";
import BrainPage from "./components/BrainPage";
import { FLAGS, reactCommits } from "./lib/perf";

// ?brain=page: Brain mode's big view on its own tab (D242), no 3D scene; anything else: the simulator.
const BIG_VIEW = new URLSearchParams(window.location.search).get("brain") === "page";

// ?perf=1: count React commits (the Phase 7 target is ~0 per second inside the 3D canvas during playback).
const app = BIG_VIEW ? (
  <BrainPage />
) : FLAGS.perf ? (
  <Profiler id="app" onRender={() => (reactCommits.count += 1)}>
    <App />
  </Profiler>
) : (
  <App />
);

createRoot(document.getElementById("root")!).render(<StrictMode>{app}</StrictMode>);
