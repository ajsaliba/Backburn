import { useEffect, useRef, useState, type CSSProperties, type RefObject } from "react";
import { useBrowserLayoutEffect } from "../useBrowserLayoutEffect";
import { currentTheme, switchTheme, type Theme } from "../theme";
import { ButtonLink, CONTAINER, NAV } from "./ui";

export { NAV };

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
    for (const id of ["top", ...NAV.map((n) => n.id)]) {
      const el = document.getElementById(id);
      if (el) observer.observe(el);
    }
    return () => observer.disconnect();
  }, []);
  return active;
}

/**
 * The yellow underline under the active link (V7, D206): ONE bar for the whole nav that glides to the section you are
 * in. It is moved with transform only (translateX to the link's left edge, scaleX to its width, from a 1 px bar), so the
 * browser never lays the header out again. Hidden over the hero (no section active) and below the `lg` breakpoint.
 */
function useNavIndicator(active: string): { navRef: RefObject<HTMLDivElement>; style: CSSProperties } {
  const navRef = useRef<HTMLDivElement>(null);
  const [box, setBox] = useState<{ x: number; w: number } | null>(null);
  useBrowserLayoutEffect(() => {
    const measure = () => {
      const link = navRef.current?.querySelector<HTMLElement>(`a[href="#${active}"]`);
      if (!link) return setBox(null);
      // Under the word, not under the link's side padding (14 px, 18 px from xl).
      const pad = parseFloat(getComputedStyle(link).paddingLeft) || 0;
      setBox({ x: link.offsetLeft + pad, w: Math.max(0, link.offsetWidth - 2 * pad) });
    };
    measure();
    window.addEventListener("resize", measure);
    return () => window.removeEventListener("resize", measure);
  }, [active]);
  return {
    navRef,
    style: box ? { transform: `translateX(${box.x}px) scaleX(${box.w})`, opacity: 1 } : { opacity: 0 },
  };
}

/** True once the page has moved: the header is see-through over the hero and gets its solid background after that. */
function useScrolled(): boolean {
  const [scrolled, setScrolled] = useState(false);
  useEffect(() => {
    const onScroll = () => setScrolled(window.scrollY > 24);
    onScroll();
    window.addEventListener("scroll", onScroll, { passive: true });
    return () => window.removeEventListener("scroll", onScroll);
  }, []);
  return scrolled;
}

/** One flame of the project mark (the old single-flame shape); Logo narrows, leans and mirrors it. */
const FLAME =
  "M16 4.5C17.6 8.6 22.5 11.4 22.5 16.6a6.5 6.5 0 0 1-13 0c0-2.8 1.3-4.6 2.8-6.1.2 2 1.1 3.2 2.3 3.6-.4-3.4.2-6.4 1.4-9.6z";

/**
 * The Backburn mark (D255): two flames leaning in until their tips meet, standing on a containment line. A backburn
 * is a fire lit on purpose to meet the main fire, so both run out of fuel where they meet. Each flame is the old
 * single-flame shape, narrowed and leaned (skewX); the right one is its mirror. Same shapes as the viewer's mark and
 * client/public/favicon.svg (the browser tab icon); change them together.
 */
export function Logo() {
  return (
    <span className="flex items-center gap-2.5">
      <svg viewBox="4 3.5 24 24" className="size-7 shrink-0" aria-hidden="true">
        <g fill="var(--accent)">
          <path transform="translate(9.2 23.4) skewX(-22.2) scale(.615 .9) translate(-16 -23.1)" d={FLAME} />
          <path transform="translate(22.8 23.4) skewX(22.2) scale(-.615 .9) translate(-16 -23.1)" d={FLAME} />
        </g>
        <path d="M7 26.5h18" stroke="var(--accent)" strokeWidth={1.8} strokeLinecap="round" />
      </svg>
      <span className="text-xl font-medium tracking-[-0.03em] whitespace-nowrap">Backburn</span>
    </span>
  );
}

/** Night / day button. The choice is shared with the viewer at /simulator/. */
function ThemeButton() {
  // Starts as the prerendered HTML has it (dark, D260), then reads the saved choice, so hydration matches the HTML.
  const [theme, setTheme] = useState<Theme>("dark");
  useEffect(() => setTheme(currentTheme()), []);
  const next: Theme = theme === "dark" ? "light" : "dark";
  return (
    <button
      type="button"
      className="press flex size-11 items-center justify-center text-fg transition hover:text-accent-ink"
      aria-label={next === "light" ? "Switch to day mode" : "Switch to night mode"}
      title={next === "light" ? "Day mode" : "Night mode"}
      onClick={() => {
        switchTheme(next);
        setTheme(next);
      }}
    >
      <svg viewBox="0 0 24 24" className="size-[18px]" fill="none" stroke="currentColor" strokeWidth={1.8} strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
        {theme === "dark" ? (
          <>
            <circle cx="12" cy="12" r="4" />
            <path d="M12 2v2M12 20v2M2 12h2M20 12h2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4" />
          </>
        ) : (
          <path d="M20 14.5A8 8 0 0 1 9.5 4a8 8 0 1 0 10.5 10.5z" />
        )}
      </svg>
    </button>
  );
}

export function Header(props: { repo: string; lookout: string }) {
  const active = useActiveSection();
  const indicator = useNavIndicator(active);
  const scrolled = useScrolled();
  const [open, setOpen] = useState(false);
  const solid = scrolled || open;

  return (
    // While see-through it sits on the dark hero, so it uses the dark tokens in both themes.
    <header className={`fixed inset-x-0 top-0 z-40 transition-[background-color,box-shadow] duration-300 ${solid ? "bg-bg shadow-[0_1px_0_var(--line-soft)]" : "console-dark bg-transparent"}`}>
      {/* The heat line (V7): a thin ember → yellow edge under the solid header. */}
      {solid && <span className="heat-line absolute inset-x-0 bottom-0 h-px opacity-60" aria-hidden="true" />}
      {/* Reading progress: the heat line fills with the page's scroll (CSS scroll-driven animation, index.css). */}
      <span className="scroll-progress heat-line absolute inset-x-0 bottom-0 h-0.5 origin-left" aria-hidden="true" />
      <nav aria-label="Main" className={`${CONTAINER} flex h-20 items-center justify-between gap-4`}>
        <a href="#top" aria-label="Backburn, back to top" onClick={() => setOpen(false)}>
          <Logo />
        </a>

        <div ref={indicator.navRef} className="relative hidden items-center lg:flex">
          <span className="nav-indicator absolute bottom-1 left-0 h-0.5 w-px origin-left bg-accent" style={indicator.style} aria-hidden="true" />
          {NAV.map((n) => (
            <a
              key={n.id}
              href={`#${n.id}`}
              aria-current={active === n.id ? "true" : undefined}
              className={`px-2 py-2 text-[15px] font-medium transition-colors xl:px-[18px] ${active === n.id ? "text-accent-ink" : "text-fg hover:text-accent-ink"}`}
            >
              {n.label}
            </a>
          ))}
          <div className="ml-3 flex items-center gap-1">
            <ThemeButton />
            <ButtonLink href="/simulator/">Launch simulator</ButtonLink>
            {/* Only on wide screens: between lg and xl the nav has no room for it (the hero has the same button). */}
            <span className="hidden min-[1400px]:contents">
              <ButtonLink href={props.lookout} variant="secondary">Open Lookout</ButtonLink>
            </span>
          </div>
        </div>

        <div className="flex items-center gap-1 lg:hidden">
          <ThemeButton />
          <button
            type="button"
            className="press flex size-11 items-center justify-center text-fg transition"
            aria-expanded={open}
            aria-controls="mobile-nav"
            aria-label={open ? "Close menu" : "Open menu"}
            onClick={() => setOpen((o) => !o)}
          >
            <svg viewBox="0 0 24 24" className="size-6" fill="none" stroke="currentColor" strokeWidth={1.75} strokeLinecap="round" aria-hidden="true">
              {/* The two lines turn into the closing cross and back. */}
              <path d="M4 8h16" className={`menu-line ${open ? "translate-y-1 rotate-45" : ""}`} />
              <path d="M4 16h16" className={`menu-line ${open ? "-translate-y-1 -rotate-45" : ""}`} />
            </svg>
          </button>
        </div>
      </nav>

      {open && (
        <div id="mobile-nav" className="menu-in h-[calc(100dvh-5rem)] overflow-y-auto bg-bg lg:hidden">
          <div className={`${CONTAINER} pt-2 pb-8`}>
            {NAV.map((n) => (
              <a key={n.id} href={`#${n.id}`} className="block border-b border-line-soft py-4 text-2xl font-medium tracking-[-0.02em]" onClick={() => setOpen(false)}>
                {n.label}
              </a>
            ))}
            <div className="mt-6 grid gap-3">
              <ButtonLink href="/simulator/">Launch simulator</ButtonLink>
              <ButtonLink href={props.lookout} variant="secondary">Open Lookout</ButtonLink>
              <ButtonLink href={props.repo} variant="secondary">
                GitHub
              </ButtonLink>
            </div>
          </div>
        </div>
      )}
    </header>
  );
}
