import type { SiteContent } from "../../../shared/content";
import { Cell, Panels, Pill, Section } from "../components/ui";

export function Project({ content }: { content: SiteContent }) {
  return (
    <Section
      id="project"
      title="Code, versions and stack"
      intro="One repository holds four version lines. The Python simulator is the only one used for training and evaluation."
    >
      <Panels className="sm:grid-cols-2">
        {content.tracks.map((t) => (
          <Cell key={t.name} rows={3}>
            <div className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1">
              <h3 className="text-2xl">{t.name}</h3>
              <p className="font-mono text-xs text-muted">{t.path}</p>
            </div>
            <p className="mt-1.5 font-mono text-[13px] break-all text-accent-ink">{t.version}</p>
            <p className="mt-3 text-[17px] leading-relaxed text-muted">{t.body}</p>
          </Cell>
        ))}
      </Panels>

      <div className="mt-24 grid gap-16 lg:grid-cols-2 lg:gap-20 xl:mt-32">
        <div data-reveal>
          <h3 className="text-[2rem] leading-tight tracking-[-0.03em]">Stack</h3>
          <dl className="mt-6 divide-y divide-line-soft border-t border-line-soft">
            {content.stack.map((s) => (
              <div key={s.area} className="grid gap-2.5 py-4 sm:grid-cols-[7rem_1fr]">
                <dt className="text-[15px] font-medium text-muted">{s.area}</dt>
                <dd className="flex flex-wrap gap-1.5">
                  {s.items.map((item) => (
                    <Pill key={item}>{item}</Pill>
                  ))}
                </dd>
              </div>
            ))}
          </dl>
        </div>
        <div data-reveal className="[--reveal-delay:80ms]">
          <h3 className="text-[2rem] leading-tight tracking-[-0.03em]">Key references</h3>
          <ul className="mt-6 divide-y divide-line-soft border-t border-line-soft text-[15px] leading-relaxed text-muted">
            {content.references.map((r) => (
              <li key={r.label} className="py-3">
                {r.href ? (
                  <a href={r.href} className="underline decoration-line underline-offset-4 transition-colors hover:text-fg hover:decoration-accent">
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
    </Section>
  );
}
