import type { SiteContent } from "../../../shared/content";
import { Card, Figure, Pill, Section } from "../components/ui";

export function Project({ content }: { content: SiteContent }) {
  return (
    <Section
      id="project"
      eyebrow="The project"
      title="Code, versions and stack"
      intro="One repository holds four version lines. The Python simulator is the only one used for training and evaluation."
    >
      <div className="grid gap-4 sm:grid-cols-2">
        {content.tracks.map((t) => (
          <Card key={t.name} rows={3}>
            <div className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1">
              <h3 className="text-2xl">{t.name}</h3>
              <p className="font-mono text-xs text-faint">{t.path}</p>
            </div>
            <p className="mt-2 font-mono text-[13px] break-all text-accent-ink">{t.version}</p>
            <p className="mt-4 leading-relaxed text-muted">{t.body}</p>
          </Card>
        ))}
      </div>

      <div className="mt-20 grid gap-12 lg:grid-cols-2 lg:gap-16">
        <div>
          <h3 className="text-3xl">Stack</h3>
          <dl className="mt-8 divide-y divide-line-soft border-y border-line-soft">
            {content.stack.map((s) => (
              <div key={s.area} className="grid gap-3 py-5 sm:grid-cols-[8rem_1fr]">
                <dt className="text-sm font-medium text-muted">{s.area}</dt>
                <dd className="flex flex-wrap gap-1.5">
                  {s.items.map((item) => (
                    <Pill key={item}>{item}</Pill>
                  ))}
                </dd>
              </div>
            ))}
          </dl>
        </div>
        <div className="space-y-10">
          <Figure
            src="/images/viewer-follow-heli.jpg"
            alt="The web viewer following a helicopter on a drop order over the fire"
            caption="Following helicopter 1 on a DROP order, drawn at true size."
          />
          <div>
            <h3 className="text-2xl">Key references</h3>
            <ul className="mt-4 space-y-2.5 text-sm leading-relaxed text-muted">
              {content.references.map((r) => (
                <li key={r.label}>
                  {r.href ? (
                    <a href={r.href} className="underline decoration-line underline-offset-4 hover:text-fg hover:decoration-accent">
                      {r.label}
                    </a>
                  ) : (
                    r.label
                  )}
                </li>
              ))}
            </ul>
          </div>
        </div>
      </div>
    </Section>
  );
}
