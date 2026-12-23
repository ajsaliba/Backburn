import { useEffect, useState } from "react";
import type { SiteContent } from "../../shared/content";

export type ContentState =
  | { status: "loading" }
  | { status: "error"; message: string }
  | { status: "ready"; content: SiteContent };

/**
 * The site text. The built page already carries it (scripts/prerender.mjs embeds it next to the prerendered HTML,
 * D260), so `initial` is set and nothing is fetched. Without it (`npm run dev`), it loads once from the Express API.
 * The type comes from the same file the server sends.
 */
export function useContent(initial?: SiteContent): ContentState {
  const [state, setState] = useState<ContentState>(initial ? { status: "ready", content: initial } : { status: "loading" });

  useEffect(() => {
    if (initial) return;
    const controller = new AbortController(); // StrictMode mounts twice in development: cancel the first request
    fetch("/api/content", { signal: controller.signal })
      .then((res) => {
        if (!res.ok) throw new Error(`The server answered ${res.status}`);
        return res.json() as Promise<SiteContent>;
      })
      .then((content) => setState({ status: "ready", content }))
      .catch((err: Error) => {
        if (err.name !== "AbortError") setState({ status: "error", message: err.message });
      });
    return () => controller.abort();
  }, [initial]);

  return state;
}
