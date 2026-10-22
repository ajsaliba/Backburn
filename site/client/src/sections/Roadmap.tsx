import type { Milestone, Step } from "../../../shared/content";
import { Point, Section } from "../components/ui";

const BADGE: Record<Milestone["status"], { label: string; dot: string }> = {
  done: { label: "Done", dot: "bg-olive" },
  current: { label: "In progress", dot: "bg-accent" },
  next: { label: "Planned", dot: "bg-line" },
};

export function Roadmap({ roadmap, limitations, updated }: { roadmap: Milestone[]; limitations: Step[]; updated: string }) {
  return (
    <Section
      id="roadmap"
      eyebrow="Roadmap"
      title="Where the project stands"
      intro={`The build finishes on November 22, 2026; the last week is for verification and the final evaluation. Status as of ${updated}.`}
      panel
    >
      <ol className="overflow-hidden rounded-2xl bg-surface">
        {roadmap.map((m) => (
          <li key={m.week} className="grid gap-2 border-b border-line-soft p-6 last:border-0 sm:grid-cols-[10rem_1fr_9rem] sm:items-center sm:gap-6 sm:px-7">
            <div>
              <p className="font-serif text-xl">{m.week}</p>
              <p className="text-sm text-faint">{m.dates}</p>
            </div>
            <p className="leading-relaxed text-muted">{m.goal}</p>
            <p className="flex items-center gap-2 text-sm font-medium sm:justify-end">
              <span className={`size-2 rounded-full ${BADGE[m.status].dot}`} aria-hidden="true" />
              {BADGE[m.status].label}
            </p>
          </li>
        ))}
      </ol>

      <h3 className="mt-16 text-3xl">Stated limitations</h3>
      <div className="mt-8 grid gap-x-10 gap-y-8 md:grid-cols-2 lg:grid-cols-3">
        {limitations.map((l) => (
          <Point key={l.title} title={l.title} body={l.body} rows />
        ))}
      </div>
    </Section>
  );
}
