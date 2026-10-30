import { Profiler, StrictMode } from "react";
import { createRoot } from "react-dom/client";
// Self-hosted fonts, the same as the project website (bundled by Vite, no font CDN; D112).
import "@fontsource-variable/inter";
import "@fontsource-variable/source-serif-4";
import "uplot/dist/uPlot.min.css";
import "./index.css";
import App from "./App";
import { FLAGS, reactCommits } from "./lib/perf";

// ?perf=1: count React commits (the Phase 7 target is ~0 per second inside the 3D canvas during playback).
const app = FLAGS.perf ? (
  <Profiler id="app" onRender={() => (reactCommits.count += 1)}>
    <App />
  </Profiler>
) : (
  <App />
);

createRoot(document.getElementById("root")!).render(<StrictMode>{app}</StrictMode>);
