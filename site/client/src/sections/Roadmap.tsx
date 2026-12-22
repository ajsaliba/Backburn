import type { CSSProperties } from "react";
import type { Milestone, Step } from "../../../shared/content";
import { Point, Section } from "../components/ui";

const STATUS: Record<Milestone["status"], { label: string; dot: string; bar: string; text: string }> = {
  done: { label: "Done", dot: "bg-success", bar: "bg-success", text: "text-success" },
  current: { label: "In progress", dot: "bg-accent", bar: "bg-accent", text: "text-accent-ink" },
  next: { label: "Planned", dot: "bg-faint", bar: "", text: "text-muted" },
};

export function Roadmap({ roadmap, limitations, updated }: { roadmap: Milestone[]; limitations: Step[]; updated: string }) {
  return (
    <Section
      id="roadmap"
      title="Where the project stands"
      intro={`Every milestone is done: the simulator froze on November 24, the baseline and enhanced models were trained and evaluated against the baselines, the paper and slides were finalized on December 7, and the project was released as open source, with a live demo, on December 8, 2026. Status as of ${updated}.`}
      band
    >
      {/* One segment per milestone: progress at a glance. The list below says the same in words. */}
      <div data-progress className="flex gap-1" aria-hidden="true">
        {roadmap.map((m, i) => (
          <span key={m.week} className="h-1 flex-1 overflow-hidden bg-panel-strong">
            {m.status !== "next" && (
              // Segments fill one after the other, up to the milestone in progress, which keeps pulsing (index.css).
              <span style={{ "--step": i } as CSSProperties} className={`segment block h-full origin-left ${STATUS[m.status].bar} ${m.status === "current" ? "segment-current" : ""}`} />
            )}
          </span>
        ))}
      </div>

      <ol data-reveal className="mt-2">
        {roadmap.map((m) => (
          <li key={m.week} className="grid gap-1.5 border-b border-line-soft py-5 sm:grid-cols-[7rem_9rem_1fr_8rem] sm:items-center sm:gap-6">
            <p className="text-xl font-medium tracking-[-0.02em]">{m.week}</p>
            <p className="text-[15px] text-muted">{m.dates}</p>
            <p className="text-[17px] leading-snug">{m.goal}</p>
            <p className={`flex items-center gap-2 text-[15px] font-medium sm:justify-end ${STATUS[m.status].text}`}>
              <span className={`size-2 rounded-full ${STATUS[m.status].dot}`} aria-hidden="true" />
              {STATUS[m.status].label}
            </p>
          </li>
        ))}
      </ol>

      <h3 data-reveal className="mt-24 text-center text-[2rem] leading-tight tracking-[-0.03em] sm:text-[2.5rem] xl:mt-32">
        Stated limitations
      </h3>
      <div className="mt-12 grid gap-x-10 gap-y-10 md:grid-cols-2 lg:grid-cols-3 xl:gap-x-16">
        {limitations.map((l) => (
          <Point key={l.title} title={l.title} body={l.body} rows />
        ))}
      </div>
    </Section>
  );
}
