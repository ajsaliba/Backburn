# Web viewer v0.1.0: first 2.5D replay viewer

**Tag:** `web-viewer-v0.1.0` · **Date:** 2026-10-13 · **Commit:** `642ec90` · **Track:** web viewer (`web/`)

A static Vite + React + TypeScript + Tailwind + React Three Fiber/drei app. It plays episodes recorded by the
Python simulator (`PROJECT.md` §10.2 format) and needs no backend.

## What's in it
- DEM terrain with a per-cell fire-state texture and an emissive glow.
- Instanced trees, shrubs and houses that char and get cut by firebreaks.
- Interpolated helicopter, truck and drone models with water-drop and spray effects.
- Sun and sky driven by the simulation clock, sector overlay.
- Timeline, metrics, wind compass and a uPlot damage chart.
- Deep links `?run=&t=&paused=1`.

**Run:** `npm --prefix web ci && npm --prefix web run dev` → http://localhost:5173
