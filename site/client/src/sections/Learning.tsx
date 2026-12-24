import type { SiteContent } from "../../../shared/content";
import { CardTitle, Cell, Panels, Point, Section } from "../components/ui";

export function Learning({ learning }: { learning: SiteContent["learning"] }) {
  return (
    <Section
      id="learning"
      title="What the commander sees, does and is rewarded for"
      intro="One learner, the commander, so this is single-agent RL with temporally extended actions. Units turn each order into minutes of work."
      band
    >
      <Panels className="md:grid-cols-3">
        <Cell rows={2}>
          <CardTitle>Observation</CardTitle>
          <ul className="mt-3 space-y-3 text-[17px] leading-relaxed text-muted">
            {learning.observation.map((o) => (
              <li key={o}>{o}</li>
            ))}
          </ul>
        </Cell>
        <Cell rows={2}>
          <CardTitle>Action</CardTitle>
          <p className="mt-3 text-[17px] leading-relaxed text-muted">{learning.action}</p>
        </Cell>
        <Cell rows={2}>
          <CardTitle>Episode end</CardTitle>
          <p className="mt-3 text-[17px] leading-relaxed text-muted">
            Terminated when no cell is burning or the fire escapes the window. Truncated at the 6 h limit.
          </p>
        </Cell>
      </Panels>

      {/* The reward as a readout that stays dark in both themes. */}
      <div data-reveal className="console-dark mt-20 bg-bg p-6 sm:p-10 xl:p-14">
        <p className="text-[15px] font-medium text-muted">Reward per decision</p>
        <pre className="mt-4 overflow-x-auto font-mono text-sm leading-relaxed text-accent-ink sm:text-[17px]">
          <code>{learning.reward}</code>
        </pre>
        <ul className="mt-8 grid gap-x-12 gap-y-3 text-[15px] leading-relaxed text-muted sm:grid-cols-2">
          {learning.rewardNotes.map((n) => (
            <li key={n}>{n}</li>
          ))}
        </ul>
      </div>

      <div className="mt-24 grid gap-x-16 gap-y-10 md:grid-cols-2 xl:mt-32">
        <div data-reveal className="md:col-span-2">
          <h3 className="text-center text-[2rem] leading-tight tracking-[-0.03em] sm:text-[2.5rem]">Two stages: exact first, then deep RL</h3>
        </div>
        {learning.stages.map((s, i) => (
          <div data-reveal key={s.title}>
            <Point index={i + 1} title={s.title} body={s.body} />
          </div>
        ))}
      </div>
    </Section>
  );
}
