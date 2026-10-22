import type { SiteContent } from "../../../shared/content";
import { Card, CardTitle, Section } from "../components/ui";

function List({ items }: { items: string[] }) {
  return (
    <ul className="divide-y divide-line-soft border-y border-line-soft">
      {items.map((item) => (
        <li key={item} className="flex gap-4 py-4 leading-relaxed">
          <span className="mt-2.5 h-px w-4 shrink-0 bg-accent" aria-hidden="true" />
          <span className="text-muted">{item}</span>
        </li>
      ))}
    </ul>
  );
}

export function Problem({ problem, summary }: { problem: SiteContent["problem"]; summary: string }) {
  return (
    <Section id="problem" eyebrow="The problem" title="Wildfire response is a sequence of hard choices" intro={summary}>
      <div className="grid gap-4 md:grid-cols-3">
        {problem.context.map((c) => (
          <Card key={c.title} rows={2}>
            <CardTitle>{c.title}</CardTitle>
            <p className="mt-3 leading-relaxed text-muted">{c.body}</p>
          </Card>
        ))}
      </div>

      <div className="mt-16 grid gap-12 md:grid-cols-2">
        <div>
          <h3 className="text-2xl">Why reinforcement learning</h3>
          <div className="mt-6">
            <List items={problem.whyRl} />
          </div>
        </div>
        <div>
          <h3 className="text-2xl">What is new here</h3>
          <div className="mt-6">
            <List items={problem.gap} />
          </div>
        </div>
      </div>
    </Section>
  );
}
