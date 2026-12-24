import { useRef, type MouseEvent } from "react";
import type { Question, SiteContent } from "../../../shared/content";
import { CONTAINER } from "../components/ui";

/**
 * One question. A native <details>, so it works without JavaScript and is searchable with Ctrl+F. The browser opens and
 * closes it in one jump; here a click slides the answer instead. A click in the middle of a slide turns it around from
 * where it is.
 */
function Item({ q, open }: { q: Question; open: boolean }) {
  const details = useRef<HTMLDetailsElement>(null);
  const answer = useRef<HTMLDivElement>(null);
  const slide = useRef<Animation | null>(null);

  const toggle = (e: MouseEvent) => {
    const d = details.current;
    const a = answer.current;
    // With reduced motion the browser's own instant toggle runs.
    if (!d || !a || window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    e.preventDefault();
    const opening = !d.open || d.hasAttribute("data-closing");
    const from = d.open ? a.offsetHeight : 0;
    slide.current?.cancel();
    d.open = true; // stays open while it closes, or there would be nothing to see
    d.toggleAttribute("data-closing", !opening);
    const to = opening ? a.scrollHeight : 0;
    const run = a.animate(
      [
        { height: `${from}px`, opacity: opening ? 0.2 : 1 },
        { height: `${to}px`, opacity: opening ? 1 : 0 },
      ],
      // Closing is a little quicker: the visitor has already moved on.
      { duration: opening ? 340 : 260, easing: "cubic-bezier(0.4, 0, 0.2, 1)" },
    );
    slide.current = run;
    run.onfinish = () => {
      slide.current = null;
      if (!opening) d.open = false;
      d.removeAttribute("data-closing");
    };
  };

  return (
    <details ref={details} open={open} className="faq border-b border-line">
      <summary
        onClick={toggle}
        className="press flex cursor-pointer list-none items-center justify-between gap-6 py-6 text-xl font-medium tracking-[-0.02em] transition-colors hover:text-accent-ink [&::-webkit-details-marker]:hidden"
      >
        {q.question}
        <svg viewBox="0 0 24 24" className="faq-icon size-5 shrink-0" fill="none" stroke="currentColor" strokeWidth={1.75} strokeLinecap="round" aria-hidden="true">
          <path d="M12 5v14M5 12h14" />
        </svg>
      </summary>
      <div ref={answer} className="overflow-hidden">
        <p className="max-w-3xl pr-8 pb-7 text-[17px] leading-relaxed text-muted">
          {q.answer}
          {q.link && (
            <>
              {" "}
              <a href={q.link.href} className="text-link">{q.link.label}</a>
            </>
          )}
        </p>
      </div>
    </details>
  );
}

/** Short answers for a first-time visitor. */
export function Questions({ questions }: { questions: SiteContent["questions"] }) {
  return (
    <section id="questions" aria-labelledby="questions-title" className="topo bg-surface">
      <div className={`${CONTAINER} grid gap-x-10 gap-y-12 py-24 sm:py-32 lg:grid-cols-12 xl:gap-x-16 xl:py-40`}>
        <h2 id="questions-title" data-reveal className="display text-balance lg:sticky lg:top-32 lg:col-span-4 lg:self-start">{questions.title}</h2>
        <div data-reveal className="border-t border-line lg:col-span-8">
          {questions.items.map((q, i) => (
            <Item key={q.question} q={q} open={i === 0} />
          ))}
        </div>
      </div>
    </section>
  );
}
