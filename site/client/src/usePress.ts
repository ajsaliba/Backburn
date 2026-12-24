import { useEffect } from "react";

/**
 * The click animation of every button (class `press`, index.css): a flash of light opens from the point that was pressed,
 * and the arrow, if the button has one, darts out and comes back in from the left. One listener for the whole page.
 * It plays on `click`, so a quick tap and the keyboard get it too, and it never delays what the button does.
 */
export function usePress(): void {
  useEffect(() => {
    const onClick = (e: MouseEvent) => {
      // Clicking a label also sends a second click to its radio button: that one is not a press.
      if (e.target instanceof HTMLInputElement) return;
      const el = e.target instanceof Element ? e.target.closest<HTMLElement>(".press") : null;
      if (!el || window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
      const box = el.getBoundingClientRect();
      // A keyboard click has no position (detail is 0): the flash then opens from the middle.
      const x = e.detail ? e.clientX - box.left : box.width / 2;
      const y = e.detail ? e.clientY - box.top : box.height / 2;
      const reach = Math.hypot(Math.max(x, box.width - x), Math.max(y, box.height - y));
      el.animate(
        [
          { clipPath: `circle(0px at ${x}px ${y}px)`, opacity: 0.28 },
          { clipPath: `circle(${reach}px at ${x}px ${y}px)`, opacity: 0 },
        ],
        { duration: 420, easing: "cubic-bezier(0.22, 1, 0.36, 1)", pseudoElement: "::before" },
      );
      el.querySelector(".press-arrow")?.animate(
        [
          { transform: "none", opacity: 1 },
          { transform: "translateX(14px)", opacity: 0, offset: 0.45 },
          { transform: "translateX(-10px)", opacity: 0, offset: 0.46 },
          { transform: "none", opacity: 1 },
        ],
        { duration: 340, easing: "ease-out" },
      );
    };
    document.addEventListener("click", onClick);
    return () => document.removeEventListener("click", onClick);
  }, []);
}
