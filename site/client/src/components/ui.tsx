/** Small building blocks shared by every section, so spacing and type stay the same across the page. */
import type { ReactNode } from "react";
import type { Stat } from "../../../shared/content";

/** Page width and side gutters, used by every section, the header and the footer. */
export const CONTAINER = "mx-auto w-full max-w-[1200px] px-5 sm:px-8";

/**
 * One page section: a small label, a serif title, an optional intro, then the content.
 * `panel` puts the whole section on a large rounded beige panel (the claude.com look for alternating blocks).
 */
export function Section(props: { id: string; eyebrow: string; title: string; intro?: string; children: ReactNode; panel?: boolean }) {
  const body = (
    <>
      <Eyebrow>{props.eyebrow}</Eyebrow>
      <h2 id={`${props.id}-title`} className="mt-4 max-w-3xl text-4xl leading-[1.1] text-balance sm:text-5xl">
        {props.title}
      </h2>
      {props.intro && <p className="mt-5 max-w-2xl text-lg leading-relaxed text-muted">{props.intro}</p>}
      <div className="mt-12">{props.children}</div>
    </>
  );

  return (
    <section id={props.id} aria-labelledby={`${props.id}-title`} className="py-10 sm:py-14">
      <div className={CONTAINER}>
        {props.panel ? <div className="rounded-[28px] bg-panel px-5 py-12 sm:rounded-[32px] sm:px-12 sm:py-16">{body}</div> : <div className="py-6 sm:py-10">{body}</div>}
      </div>
    </section>
  );
}

export function Eyebrow(props: { children: ReactNode }) {
  return (
    <p className="flex items-center gap-2 text-sm font-medium text-muted">
      <span className="size-1.5 rounded-full bg-accent" aria-hidden="true" />
      {props.children}
    </p>
  );
}

/**
 * Row alignment across sibling cards (CSS subgrid). A card with `rows={n}` spans n rows of its parent grid and puts
 * each direct child in one of them, so in a row of cards every title, tag line and body starts at the same height,
 * even when one title wraps to two lines. The parent must be a `grid`; children keep their own margins (gap-y-0).
 */
const ROW_SPAN: Record<number, string> = { 2: "row-span-2", 3: "row-span-3", 4: "row-span-4" };
export function aligned(rows?: number): string {
  return rows ? `grid grid-rows-subgrid gap-y-0 content-start ${ROW_SPAN[rows]}` : "";
}

export function Card(props: { children: ReactNode; className?: string; rows?: number }) {
  return (
    <div className={`rounded-2xl border border-line-soft bg-surface p-6 sm:p-7 ${aligned(props.rows)} ${props.className ?? ""}`}>
      {props.children}
    </div>
  );
}

export function CardTitle(props: { children: ReactNode }) {
  return <h3 className="text-xl leading-snug">{props.children}</h3>;
}

export function Pill(props: { children: ReactNode }) {
  return (
    <span className="inline-flex items-center rounded-md border border-line-soft bg-panel px-2 py-0.5 font-mono text-[12px] text-fg">
      {props.children}
    </span>
  );
}

/** A row of big serif numbers with their labels, separated by thin lines. */
export function StatGrid(props: { stats: Stat[]; columns?: string; compact?: boolean }) {
  // compact: smaller numbers for rows of six, so a value like "128 or 192" stays on one line.
  const size = props.compact ? "text-3xl whitespace-nowrap xl:text-4xl" : "text-4xl sm:text-5xl";
  return (
    <dl className={`grid gap-y-8 ${props.columns ?? "grid-cols-2 lg:grid-cols-4"}`}>
      {props.stats.map((s) => (
        // flex-col + order-first: the number shows above its label, while the HTML keeps <dt> (term) before <dd>.
        <div key={s.label} className="flex flex-col gap-2 border-l border-line pr-4 pl-5">
          <dt className="text-sm leading-snug text-muted">{s.label}</dt>
          <dd className={`order-first font-serif leading-none tracking-tight ${size}`}>{s.value}</dd>
        </div>
      ))}
    </dl>
  );
}

/** A title + sentence, optionally numbered with a serif clay numeral; used for steps, physics and limitations. */
export function Point(props: { index?: number; title: string; body: string; rows?: boolean }) {
  if (props.rows) {
    // Aligned variant (no index): title and body sit on shared rows, so bodies start level across the grid row.
    return (
      <div className={aligned(2)}>
        <h3 className="text-xl leading-snug">{props.title}</h3>
        <p className="mt-2 leading-relaxed text-muted">{props.body}</p>
      </div>
    );
  }
  return (
    <div className="flex gap-5">
      {props.index !== undefined && (
        <span className="w-7 shrink-0 font-serif text-2xl leading-none text-accent-ink" aria-hidden="true">
          {String(props.index).padStart(2, "0")}
        </span>
      )}
      <div>
        <h3 className="text-xl leading-snug">{props.title}</h3>
        <p className="mt-2 leading-relaxed text-muted">{props.body}</p>
      </div>
    </div>
  );
}

/** A screenshot on a beige mat with rounded corners, plus a caption. */
export function Figure(props: { src: string; alt: string; caption: string; eager?: boolean }) {
  return (
    <figure>
      <div className="rounded-[20px] bg-panel-strong p-1.5 sm:p-2">
        <img
          src={props.src}
          alt={props.alt}
          loading={props.eager ? "eager" : "lazy"}
          width={1600}
          height={1000}
          className="aspect-[16/10] w-full rounded-[14px] object-cover"
        />
      </div>
      <figcaption className="mt-3 px-1 text-sm leading-relaxed text-faint">{props.caption}</figcaption>
    </figure>
  );
}

/** The two button styles: solid ink (primary) and outlined (secondary), 8 px corners like claude.com. */
export function ButtonLink(props: { href: string; children: ReactNode; variant?: "primary" | "secondary" }) {
  const look =
    props.variant === "secondary"
      ? "border border-line bg-surface text-fg hover:bg-panel"
      : "bg-fg text-bg hover:opacity-85";
  return (
    <a href={props.href} className={`inline-flex h-11 items-center justify-center rounded-lg px-5 text-[15px] font-medium transition ${look}`}>
      {props.children}
    </a>
  );
}
