import type { Step } from "../../../shared/content";
import { aligned, Section } from "../components/ui";

/** The five-layer pipeline: numbered cards joined by a thin line (a column on phones). */
export function Approach({ pipeline }: { pipeline: Step[] }) {
  return (
    <Section
      id="approach"
      eyebrow="Approach"
      title="From real terrain to a tested commander"
      intro="Five layers, each built and tested on its own. Only the commander learns; everything below it is physics and scripts."
      panel
    >
      <ol className="grid gap-3 md:grid-cols-5">
        {pipeline.map((step, i) => (
          <li key={step.title} className={`rounded-2xl bg-surface p-6 ${aligned(3)}`}>
            <span className="font-serif text-3xl leading-none text-accent-ink">{String(i + 1).padStart(2, "0")}</span>
            <h3 className="mt-6 text-xl">{step.title}</h3>
            <p className="mt-2 text-sm leading-relaxed text-muted">{step.body}</p>
          </li>
        ))}
      </ol>
    </Section>
  );
}
