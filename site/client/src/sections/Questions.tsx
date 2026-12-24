import type { SiteContent } from "../../../shared/content";
import { CONTAINER } from "../components/ui";

/** Short answers for a first-time visitor. Native <details>: works without JavaScript and is searchable with Ctrl+F. */
export function Questions({ questions }: { questions: SiteContent["questions"] }) {
  return (
    <section id="questions" aria-labelledby="questions-title" className="topo bg-surface">
      <div className={`${CONTAINER} grid gap-x-10 gap-y-12 py-24 sm:py-32 lg:grid-cols-12 xl:gap-x-16 xl:py-40`}>
        <h2 id="questions-title" data-reveal className="display text-balance lg:sticky lg:top-32 lg:col-span-4 lg:self-start">{questions.title}</h2>
        <div data-reveal className="border-t border-line lg:col-span-8">
          {questions.items.map((q, i) => (
            <details key={q.question} open={i === 0} className="group border-b border-line">
              <summary className="flex cursor-pointer list-none items-center justify-between gap-6 py-6 text-xl font-medium tracking-[-0.02em] transition-colors hover:text-accent-ink [&::-webkit-details-marker]:hidden">
                {q.question}
                <svg viewBox="0 0 24 24" className="size-5 shrink-0 transition-transform duration-200 group-open:rotate-45 motion-reduce:transition-none" fill="none" stroke="currentColor" strokeWidth={1.75} strokeLinecap="round" aria-hidden="true">
                  <path d="M12 5v14M5 12h14" />
                </svg>
              </summary>
              <p className="max-w-3xl pr-8 pb-7 text-[17px] leading-relaxed text-muted">
                {q.answer}
                {q.link && (
                  <>
                    {" "}
                    <a href={q.link.href} className="text-link">{q.link.label}</a>
                  </>
                )}
              </p>
            </details>
          ))}
        </div>
      </div>
    </section>
  );
}
