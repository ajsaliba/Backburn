import { useEffect, useState } from "react";
import { CONTAINER } from "./ui";

export const NAV = [
  { id: "problem", label: "Problem" },
  { id: "approach", label: "Approach" },
  { id: "simulator", label: "Simulator" },
  { id: "learning", label: "Learning" },
  { id: "evaluation", label: "Evaluation" },
  { id: "roadmap", label: "Roadmap" },
  { id: "team", label: "Team" },
];

/** Highlights the nav link of the section currently in the middle of the screen. */
function useActiveSection(): string {
  const [active, setActive] = useState("");
  useEffect(() => {
    const observer = new IntersectionObserver(
      (entries) => {
        for (const e of entries) if (e.isIntersecting) setActive(e.target.id);
      },
      { rootMargin: "-45% 0px -50% 0px" }, // a thin band across the middle of the viewport
    );
    for (const { id } of NAV) {
      const el = document.getElementById(id);
      if (el) observer.observe(el);
    }
    return () => observer.disconnect();
  }, []);
  return active;
}

/** True once the page is scrolled, to show the header's bottom border only when content passes under it. */
function useScrolled(): boolean {
  const [scrolled, setScrolled] = useState(false);
  useEffect(() => {
    const onScroll = () => setScrolled(window.scrollY > 8);
    onScroll();
    window.addEventListener("scroll", onScroll, { passive: true });
    return () => window.removeEventListener("scroll", onScroll);
  }, []);
  return scrolled;
}

/**
 * The mark: a bare clay flame with a hollow core (evenodd cuts it out, so the page shows through) standing on a
 * containment line. Same shapes as client/public/favicon.svg (the browser tab icon); change both together.
 */
export function Logo() {
  return (
    <span className="flex items-center gap-2.5">
      <svg viewBox="4 3.5 24 24" className="size-7" aria-hidden="true">
        <path
          d="M16 4.5C17.6 8.6 22.5 11.4 22.5 16.6a6.5 6.5 0 0 1-13 0c0-2.8 1.3-4.6 2.8-6.1.2 2 1.1 3.2 2.3 3.6-.4-3.4.2-6.4 1.4-9.6zM16 13.2c.8 1.8 2.7 3 2.7 5.1a2.7 2.7 0 0 1-5.4 0c0-1.9 1.6-3.1 2.7-5.1z"
          fill="var(--accent)"
          fillRule="evenodd"
        />
        <path d="M7 26.5h18" stroke="var(--accent)" strokeWidth={1.8} strokeLinecap="round" />
      </svg>
      <span className="font-serif text-xl tracking-tight">Wildfire RL</span>
    </span>
  );
}

export function Header(props: { repo: string }) {
  const active = useActiveSection();
  const scrolled = useScrolled();
  const [open, setOpen] = useState(false);

  const link = (id: string) =>
    `rounded-lg px-3 py-2 text-[15px] transition-colors hover:bg-panel ${active === id ? "text-fg bg-panel" : "text-muted hover:text-fg"}`;

  return (
    <header
      className={`sticky top-0 z-40 border-b bg-bg/90 backdrop-blur-md transition-colors ${scrolled || open ? "border-line-soft" : "border-transparent"}`}
    >
      <nav aria-label="Main" className={`${CONTAINER} flex h-16 items-center justify-between`}>
        <a href="#top" aria-label="Wildfire RL, back to top" onClick={() => setOpen(false)}>
          <Logo />
        </a>

        <div className="hidden items-center gap-0.5 lg:flex">
          {NAV.map((n) => (
            <a key={n.id} href={`#${n.id}`} className={link(n.id)} aria-current={active === n.id ? "true" : undefined}>
              {n.label}
            </a>
          ))}
        </div>

        <div className="hidden items-center gap-2 lg:flex">
          <a href="/simulator/" className="inline-flex h-9 items-center rounded-lg border border-line bg-surface px-4 text-[15px] font-medium text-fg hover:bg-panel">
            Live viewer
          </a>
          <a href={props.repo} className="inline-flex h-9 items-center rounded-lg bg-fg px-4 text-[15px] font-medium text-bg transition-opacity hover:opacity-85">
            View on GitHub
          </a>
        </div>

        <button
          type="button"
          className="rounded-lg p-2 text-fg hover:bg-panel lg:hidden"
          aria-expanded={open}
          aria-controls="mobile-nav"
          aria-label={open ? "Close menu" : "Open menu"}
          onClick={() => setOpen((o) => !o)}
        >
          <svg viewBox="0 0 24 24" className="size-6" fill="none" stroke="currentColor" strokeWidth={1.75} strokeLinecap="round" aria-hidden="true">
            {open ? <path d="M6 6l12 12M18 6L6 18" /> : <path d="M4 8h16M4 16h16" />}
          </svg>
        </button>
      </nav>

      {open && (
        <div id="mobile-nav" className="border-t border-line-soft bg-bg lg:hidden">
          <div className={`${CONTAINER} pt-2 pb-5`}>
            {NAV.map((n) => (
              <a
                key={n.id}
                href={`#${n.id}`}
                className="block border-b border-line-soft py-3.5 font-serif text-2xl last-of-type:border-0"
                onClick={() => setOpen(false)}
              >
                {n.label}
              </a>
            ))}
            <a href="/simulator/" className="mt-4 flex h-11 items-center justify-center rounded-lg border border-line bg-surface text-[15px] font-medium text-fg">
              Live viewer
            </a>
            <a href={props.repo} className="mt-3 flex h-11 items-center justify-center rounded-lg bg-fg text-[15px] font-medium text-bg">
              View on GitHub
            </a>
          </div>
        </div>
      )}
    </header>
  );
}
