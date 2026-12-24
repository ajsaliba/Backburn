import type { SiteContent } from "../../../shared/content";
import { SocialLink } from "../components/SocialLink";
import { Panels, Section } from "../components/ui";

/** Credits: the two people who designed and built the project, each with a square profile picture. */
export function Team({ credits }: { credits: SiteContent["credits"] }) {
  return (
    <Section id="team" title={credits.title} intro={credits.body}>
      <Panels className="mx-auto max-w-4xl sm:grid-cols-2">
        {credits.people.map((p) => (
          <div key={p.name} className="rule-draw flex items-center gap-5 border-t border-line pt-6">
            <img src={p.photo} alt={`Portrait of ${p.name}`} loading="lazy" width={480} height={480} className="size-24 shrink-0 object-cover" />
            <div>
              <p className="text-2xl font-medium tracking-[-0.02em]">{p.name}</p>
              <div className="mt-2.5">
                <SocialLink name="LinkedIn" href={p.linkedin} of={p.name} />
              </div>
            </div>
          </div>
        ))}
      </Panels>
    </Section>
  );
}
