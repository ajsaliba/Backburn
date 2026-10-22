import type { SiteContent } from "../../../shared/content";
import { Card, CardTitle, Point, Section } from "../components/ui";

export function Learning({ learning }: { learning: SiteContent["learning"] }) {
  return (
    <Section
      id="learning"
      eyebrow="Learning"
      title="What the commander sees, does and is paid for"
      intro="One learner, the commander, so this is single-agent RL with temporally extended actions. Units turn each order into minutes of work."
      panel
    >
      <div className="grid gap-3 md:grid-cols-3">
        <Card rows={2}>
          <CardTitle>Observation</CardTitle>
          <ul className="mt-3 space-y-3 leading-relaxed text-muted">
            {learning.observation.map((o) => (
              <li key={o}>{o}</li>
            ))}
          </ul>
        </Card>
        <Card rows={2}>
          <CardTitle>Action</CardTitle>
          <p className="mt-3 leading-relaxed text-muted">{learning.action}</p>
        </Card>
        <Card rows={2}>
          <CardTitle>Episode end</CardTitle>
          <p className="mt-3 leading-relaxed text-muted">
            Terminated when no cell is burning or the fire escapes the window. Truncated at the 6 h limit.
          </p>
        </Card>
      </div>

      {/* The reward as a dark code block, the way claude.com shows code. */}
      <div className="mt-3 rounded-2xl bg-inverse p-6 text-inverse-fg sm:p-8">
        <p className="text-sm font-medium text-inverse-muted">Reward per decision</p>
        <pre className="mt-4 overflow-x-auto font-mono text-[13px] leading-relaxed sm:text-sm">
          <code>{learning.reward}</code>
        </pre>
        <ul className="mt-6 grid gap-x-8 gap-y-3 border-t border-white/10 pt-6 text-sm leading-relaxed text-inverse-muted sm:grid-cols-2">
          {learning.rewardNotes.map((n) => (
            <li key={n} className="flex gap-3">
              <span className="mt-2 size-1.5 shrink-0 rounded-full bg-accent" aria-hidden="true" />
              {n}
            </li>
          ))}
        </ul>
      </div>

      <h3 className="mt-16 text-3xl">Two stages: exact first, then deep RL</h3>
      <div className="mt-8 grid gap-10 md:grid-cols-2">
        {learning.stages.map((s, i) => (
          <Point key={s.title} index={i + 1} title={s.title} body={s.body} />
        ))}
      </div>
    </Section>
  );
}
