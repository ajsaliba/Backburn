import { useBrowserLayoutEffect } from "./useBrowserLayoutEffect";

/** Everything that plays its entrance when it scrolls into view (the styles are in index.css). */
const TARGETS = "[data-reveal], [data-reveal-group] > *, [data-chain], [data-progress]";

/**
 * Marks elements `.is-in` the first time they come into view, once the content has arrived.
 *
 * The hidden starting state only applies under `html.motion`, and that class is only set here: if this code doesn't
 * run, or the visitor asked for reduced motion, every element is simply visible. Layout effect (in the browser), so the class is set
 * before the first paint and nothing flashes.
 */
export function useReveal(ready: boolean): void {
  useBrowserLayoutEffect(() => {
    if (!ready || !window.matchMedia("(prefers-reduced-motion: no-preference)").matches) return;
    document.documentElement.classList.add("motion");
    const observer = new IntersectionObserver(
      (entries) => {
        for (const entry of entries) {
          if (entry.isIntersecting) {
            entry.target.classList.add("is-in");
            observer.unobserve(entry.target); // once only: nothing replays when scrolling back
          }
        }
      },
      { rootMargin: "0px 0px -8% 0px" }, // starts just after the element's top edge clears the bottom of the screen
    );
    document.querySelectorAll(TARGETS).forEach((el) => observer.observe(el));
    return () => observer.disconnect();
  }, [ready]);
}
