import type { SiteContent } from "../../../shared/content";
import { CardTitle, Cell, Checks, CONTAINER, Panels, StatGrid, Statement } from "../components/ui";

export function Problem({ problem, summary, stats }: { problem: SiteContent["problem"]; summary: string; stats: SiteContent["project"]["stats"] }) {
  return (
    <section id="problem" aria-labelledby="problem-title">
      <div className={`${CONTAINER} pt-16 sm:pt-24`}>
        <StatGrid stats={stats} count />
      </div>

      <div className={`${CONTAINER} py-24 sm:py-32 xl:py-40`}>
        <Statement id="problem" title="Wildfire response is a sequence of hard choices" intro={summary} />

        <div className="mt-16 xl:mt-24">
          <Panels className="md:grid-cols-3">
            {problem.context.map((c) => (
              <Cell key={c.title} rows={2}>
                <CardTitle>{c.title}</CardTitle>
                <p className="mt-3 text-[17px] leading-relaxed text-muted">{c.body}</p>
              </Cell>
            ))}
          </Panels>
        </div>

        <div className="mx-auto mt-24 grid max-w-5xl gap-16 md:grid-cols-2 md:gap-20 xl:mt-32">
          <div data-reveal>
            <h3 className="mb-6 text-[2rem] leading-tight tracking-[-0.03em]">Why reinforcement learning</h3>
            <Checks items={problem.whyRl} />
          </div>
          <div data-reveal className="[--reveal-delay:80ms]">
            <h3 className="mb-6 text-[2rem] leading-tight tracking-[-0.03em]">What is new here</h3>
            <Checks items={problem.gap} />
          </div>
        </div>
      </div>
    </section>
  );
}
