// The console's three sizes (V6b): Rail (icons + small labels) ↔ Panel ↔ Large detail. The rail is never hidden, so
// there is always a way back. The chosen size and section are remembered per browser (a convenience only: the page
// works the same when storage is blocked), and a deep link wins over what was remembered.

export type ConsoleSize = "rail" | "panel" | "large";
export type ConsoleTab = "command" | "incident" | "layers" | "live";

const SIZES: ConsoleSize[] = ["rail", "panel", "large"];
const TABS: ConsoleTab[] = ["command", "incident", "layers", "live"];
const KEY = "wildfire.viewer.console";

/** One step wider (+1, key `]`) or narrower (−1, key `[`); stops at Rail and Large. */
export function stepConsole(size: ConsoleSize, by: 1 | -1): ConsoleSize {
  return SIZES[Math.max(0, Math.min(SIZES.length - 1, SIZES.indexOf(size) + by))];
}

/** What was remembered in this browser, or null. */
export function rememberedConsole(): { size: ConsoleSize; tab: ConsoleTab } | null {
  try {
    const v = JSON.parse(window.localStorage.getItem(KEY) ?? "null") as { size?: string; tab?: string } | null;
    if (!v || !SIZES.includes(v.size as ConsoleSize)) return null;
    return { size: v.size as ConsoleSize, tab: TABS.includes(v.tab as ConsoleTab) ? (v.tab as ConsoleTab) : "command" };
  } catch {
    return null;
  }
}

export function rememberConsole(size: ConsoleSize, tab: ConsoleTab): void {
  try {
    window.localStorage.setItem(KEY, JSON.stringify({ size, tab }));
  } catch {
    /* storage blocked: nothing is remembered, nothing breaks */
  }
}

/**
 * The size to start with. Deep link first: `?console=rail|panel|large`, the older `?panel=0` / `?nav=0` (= rail) and
 * `?panel=1` (= panel); then the remembered size; then `fallback` (the panel on a wide window, the rail below).
 */
export function startConsole(params: URLSearchParams, fallback: ConsoleSize): ConsoleSize {
  const asked = params.get("console");
  if (SIZES.includes(asked as ConsoleSize)) return asked as ConsoleSize;
  if (params.get("panel") === "0" || params.get("nav") === "0") return "rail";
  if (params.get("panel") === "1") return "panel";
  return rememberedConsole()?.size ?? fallback;
}
