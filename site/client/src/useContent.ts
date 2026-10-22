import { useEffect, useState } from "react";
import type { SiteContent } from "../../shared/content";

export type ContentState =
  | { status: "loading" }
  | { status: "error"; message: string }
  | { status: "ready"; content: SiteContent };

/** Loads the site text from the Express API once. The type comes from the same file the server sends. */
export function useContent(): ContentState {
  const [state, setState] = useState<ContentState>({ status: "loading" });

  useEffect(() => {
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
  }, []);

  return state;
}
