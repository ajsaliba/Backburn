/**
 * Night (default) or day mode. Stored under the viewer's key (web/src/App.tsx), so a choice made on the site also holds
 * in the simulator at /simulator/ and the other way round: both are served from the same origin.
 */
export type Theme = "dark" | "light";

const KEY = "viewer-theme";

/** The saved choice. Browser storage can be blocked (private windows), and then the page simply stays dark. */
export function currentTheme(): Theme {
  try {
    return window.localStorage.getItem(KEY) === "light" ? "light" : "dark";
  } catch {
    return "dark";
  }
}

/** The header button: a short crossfade between the themes where the browser can do it, otherwise an instant change. */
export function switchTheme(theme: Theme): void {
  if (typeof document.startViewTransition === "function" && window.matchMedia("(prefers-reduced-motion: no-preference)").matches) {
    document.startViewTransition(() => applyTheme(theme));
  } else {
    applyTheme(theme);
  }
}

/** Switches the page's tokens (index.css reads `data-theme`) and remembers the choice. */
export function applyTheme(theme: Theme): void {
  document.documentElement.dataset.theme = theme;
  try {
    window.localStorage.setItem(KEY, theme);
  } catch {
    // Storage blocked: the theme still applies until the page is reloaded.
  }
}
