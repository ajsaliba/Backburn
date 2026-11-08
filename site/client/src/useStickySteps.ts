import { useCallback, useEffect, useRef, useState } from "react";

/**
 * Drives a pinned section: the section is several screens tall, its content stays stuck to the screen, and how far the
 * page has scrolled through it decides which step is open.
 *
 * Only the index is React state, and it changes a handful of times per pass, so scrolling causes almost no rendering.
 */
export function useStickySteps(count: number) {
  const sectionRef = useRef<HTMLDivElement>(null);
  const [active, setActive] = useState(0);

  useEffect(() => {
    const onScroll = () => {
      const section = sectionRef.current;
      if (!section) return;
      const rect = section.getBoundingClientRect();
      const distance = rect.height - window.innerHeight;
      if (distance <= 0) return;
      const progress = Math.min(0.999, Math.max(0, -rect.top / distance));
      setActive(Math.floor(progress * count));
    };
    onScroll();
    window.addEventListener("scroll", onScroll, { passive: true });
    window.addEventListener("resize", onScroll);
    return () => {
      window.removeEventListener("scroll", onScroll);
      window.removeEventListener("resize", onScroll);
    };
  }, [count]);

  /** Clicking a closed step scrolls to the middle of its part of the section. */
  const goTo = useCallback(
    (step: number) => {
      const section = sectionRef.current;
      if (!section) return;
      const distance = section.offsetHeight - window.innerHeight;
      const top = section.getBoundingClientRect().top + window.scrollY + ((step + 0.5) / count) * distance;
      window.scrollTo({ top, behavior: "smooth" });
    },
    [count],
  );

  return { sectionRef, active, goTo };
}
