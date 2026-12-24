/** Small building blocks shared by every section, so spacing and type stay the same across the page. */
import { useEffect, useRef, type ReactNode } from "react";
import type { Stat } from "../../../shared/content";

/** The page's sections in order: the header's links and the footer's list. */
export const NAV = [
  { id: "problem", label: "Problem" },
  { id: "approach", label: "Approach" },
  { id: "simulator", label: "Simulator" },
  { id: "compare", label: "Compare" },
  { id: "lookout", label: "Lookout" },
  { id: "questions", label: "Questions" },
  { id: "team", label: "Team" },
];

/** Page width and side gutters, used by every section, the header and the footer. */
export const CONTAINER = "mx-auto w-full max-w-[1680px] px-5 sm:px-8 xl:px-[72px]";

/** The large centred headline that opens a section: one idea, with a lot of room around it. */
export function Statement(props: { id: string; title: string; intro?: string }) {
  return (
    // One entrance (index.css, `.statement`): the headline rises out of a mask, then the intro fades in.
    <div data-reveal className="statement mx-auto max-w-5xl text-center [--reveal-y:18px]">
      <div className="statement-mask">
        <h2 id={`${props.id}-title`} className="display text-balance">
          {props.title}
        </h2>
      </div>
      {props.intro && <p className="statement-intro mx-auto mt-6 max-w-2xl text-lg leading-relaxed text-muted sm:text-xl">{props.intro}</p>}
    </div>
  );
}

/** One page section: a statement, then the content. `band` puts it on the raised surface colour, over contour lines. */
export function Section(props: { id: string; title: string; intro?: string; children: ReactNode; band?: boolean }) {
  return (
    <section id={props.id} aria-labelledby={`${props.id}-title`} className={props.band ? "topo bg-surface" : ""}>
      <div className={`${CONTAINER} py-24 sm:py-32 xl:py-40`}>
        <Statement id={props.id} title={props.title} intro={props.intro} />
        <div className="mt-16 xl:mt-24">{props.children}</div>
      </div>
    </section>
  );
}

/**
 * Row alignment across sibling columns (CSS subgrid). A column with `rows={n}` spans n rows of its parent grid and puts
 * each direct child in one of them, so in a row of columns every title and body starts at the same height, even when
 * one title wraps to two lines. The parent must be a `grid`; children keep their own margins (gap-y-0).
 */
const ROW_SPAN: Record<number, string> = { 2: "row-span-2", 3: "row-span-3", 4: "row-span-4" };
export function aligned(rows?: number): string {
  return rows ? `grid grid-rows-subgrid gap-y-0 content-start ${ROW_SPAN[rows]}` : "";
}

/** Columns separated by space, each opened by a thin line. Give it the column count in `className`. */
export function Panels(props: { children: ReactNode; className?: string }) {
  return <div data-reveal-group className={`grid gap-x-10 gap-y-12 xl:gap-x-16 ${props.className ?? ""}`}>{props.children}</div>;
}

/** One column of `Panels`. */
export function Cell(props: { children: ReactNode; className?: string; rows?: number }) {
  return <div className={`rule-draw border-t border-line pt-6 ${aligned(props.rows)} ${props.className ?? ""}`}>{props.children}</div>;
}

export function CardTitle(props: { children: ReactNode }) {
  return <h3 className="text-2xl leading-tight">{props.children}</h3>;
}

/** The round tick that marks every item of a list. */
export function Tick() {
  return (
    <span className="flex size-[22px] shrink-0 items-center justify-center rounded-full bg-accent text-on-accent" aria-hidden="true">
      <svg viewBox="0 0 24 24" className="size-3.5" fill="none" stroke="currentColor" strokeWidth={3} strokeLinecap="round" strokeLinejoin="round">
        <path d="M5 13l4.5 4.5L19 7.5" />
      </svg>
    </span>
  );
}

/** A list with a tick on every row and a thin line between rows. */
export function Checks(props: { items: string[] }) {
  return (
    <ul className="divide-y divide-line-soft border-t border-line-soft">
      {props.items.map((item) => (
        <li key={item} className="flex items-start gap-4 py-4 text-[17px] leading-snug">
          <Tick />
          {item}
        </li>
      ))}
    </ul>
  );
}

/**
 * A value that counts up from zero when `count` is set and it first comes into view, like an instrument settling on its
 * reading. The text only ever ends on the content's own string; values that aren't "number + unit" and reduced motion
 * just show it. The number changes on every frame, so it is written through a ref, without a React render each time.
 */
function StatValue(props: { value: string; count?: boolean; className: string }) {
  const ref = useRef<HTMLElement>(null);
  useEffect(() => {
    const match = props.value.match(/^(\d+)( ?[a-z]+)?$/);
    const el = ref.current;
    if (!props.count || !match || !el || !window.matchMedia("(prefers-reduced-motion: no-preference)").matches) return;
    const target = Number(match[1]);
    const unit = match[2] ?? "";
    const durationMs = 900;
    let frame = 0;
    el.textContent = `0${unit}`;
    const observer = new IntersectionObserver(([entry]) => {
      if (!entry.isIntersecting) return;
      observer.disconnect();
      const start = performance.now();
      const tick = (now: number) => {
        const progress = Math.max(0, Math.min(1, (now - start) / durationMs));
        const eased = 1 - (1 - progress) ** 3; // fast at first, settling at the end
        el.textContent = `${Math.round(target * eased)}${unit}`;
        if (progress < 1) frame = requestAnimationFrame(tick);
      };
      frame = requestAnimationFrame(tick);
    });
    observer.observe(el);
    return () => {
      observer.disconnect();
      cancelAnimationFrame(frame);
      el.textContent = props.value;
    };
  }, [props.value, props.count]);
  return (
    <dd ref={ref} className={props.className}>
      {props.value}
    </dd>
  );
}

/** Large readouts in columns: a value over its label. */
export function StatGrid(props: { stats: Stat[]; columns?: string; count?: boolean }) {
  return (
    <dl data-reveal className={`grid gap-x-10 gap-y-10 ${props.columns ?? "grid-cols-2 lg:grid-cols-4"}`}>
      {props.stats.map((s) => (
        // flex-col + order-first: the number shows above its label, while the HTML keeps <dt> (term) before <dd>.
        <div key={s.label} className="rule-draw flex flex-col gap-3 border-t border-line pt-6">
          <dt className="text-[15px] leading-snug text-muted">{s.label}</dt>
          <StatValue value={s.value} count={props.count} className="order-first text-5xl leading-none font-medium tracking-[-0.04em] sm:text-6xl" />
        </div>
      ))}
    </dl>
  );
}

/** A product section's opening: the headline on the left, the explanation (and buttons) on the right. */
export function SplitHeading(props: { id: string; title: string; intro: string; children?: ReactNode }) {
  return (
    <div data-reveal className="grid gap-x-10 gap-y-6 lg:grid-cols-12 lg:items-end xl:gap-x-16">
      <h2 id={`${props.id}-title`} className="display text-balance lg:col-span-7">
        {props.title}
      </h2>
      <div className="lg:col-span-5">
        <p className="text-lg leading-relaxed text-muted sm:text-xl">{props.intro}</p>
        {props.children && <div className="mt-6 flex flex-col gap-3 sm:flex-row">{props.children}</div>}
      </div>
    </div>
  );
}

/**
 * A product picture. `avif` is a path without its ending, saved at 800 and 1600 px wide (`<avif>-800.avif`); `src` is a
 * single file. Inside a link (a `group` parent) the picture zooms slightly in its frame on hover.
 */
export function Photo(props: { avif?: string; src?: string; alt: string; width: number; height: number; sizes?: string; className?: string }) {
  return (
    <div className={`overflow-hidden border border-line-soft ${props.className ?? ""}`}>
      <img
        src={props.src ?? `${props.avif}-1600.avif`}
        srcSet={props.avif && `${props.avif}-800.avif 800w, ${props.avif}-1600.avif 1600w`}
        sizes={props.sizes}
        alt={props.alt}
        loading="lazy"
        width={props.width}
        height={props.height}
        className="size-full object-cover transition-transform duration-500 ease-out group-hover:scale-[1.02] motion-reduce:transition-none"
      />
    </div>
  );
}

/** The arrow on every button; it moves a little when the button is hovered. */
function Arrow() {
  return (
    <svg viewBox="0 0 24 24" className="size-4 transition-transform duration-200 group-hover/button:translate-x-1 motion-reduce:transition-none" fill="none" stroke="currentColor" strokeWidth={2} strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d="M5 12h14M13 6l6 6-6 6" />
    </svg>
  );
}

/** The two button styles, both square with an arrow: solid Nomex yellow (the main action) and outlined (everything else). */
export function ButtonLink(props: { href: string; children: ReactNode; variant?: "primary" | "secondary"; className?: string }) {
  const look =
    props.variant === "secondary"
      ? "border border-line text-fg hover:border-fg"
      : "btn-sheen bg-accent text-on-accent hover:brightness-110";
  return (
    <a
      href={props.href}
      className={`group/button inline-flex h-11 shrink-0 items-center whitespace-nowrap justify-center gap-2.5 px-5 text-[15px] font-medium transition duration-150 active:scale-[0.97] motion-reduce:active:scale-100 ${look} ${props.className ?? ""}`}
    >
      {props.children}
      <Arrow />
    </a>
  );
}

/** The play triangle: on every recorded episode, and on the hero clip's control. */
export function PlayIcon(props: { className?: string }) {
  return (
    <svg viewBox="0 0 24 24" className={props.className ?? "size-3.5"} fill="currentColor" aria-hidden="true">
      <path d="M7 4.5v15l12-7.5z" />
    </svg>
  );
}
