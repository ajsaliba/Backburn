import { useEffect, useLayoutEffect } from "react";

/**
 * useLayoutEffect in the browser (runs before the first paint, so nothing flashes), useEffect when the page is
 * rendered to HTML at build time (scripts/prerender.mjs, D260). Neither runs on the server; this only keeps React from
 * warning that a layout effect cannot be part of server-rendered HTML.
 */
export const useBrowserLayoutEffect = typeof window === "undefined" ? useEffect : useLayoutEffect;
