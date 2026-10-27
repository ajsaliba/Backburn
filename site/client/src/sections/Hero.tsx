import type { SiteContent } from "../../../shared/content";
import { ButtonLink, CONTAINER, Figure, StatGrid } from "../components/ui";

export function Hero({ project }: { project: SiteContent["project"] }) {
  return (
    <section id="top" className="pt-14 pb-10 sm:pt-24 sm:pb-14">
      <div className={`${CONTAINER} text-center`}>
        <p className="text-sm font-medium text-muted">{project.eyebrow}</p>
        <h1 className="mx-auto mt-5 max-w-4xl text-[2.75rem] leading-[1.05] text-balance sm:text-7xl">{project.title}</h1>
        <p className="mx-auto mt-6 max-w-2xl font-serif text-xl leading-relaxed text-muted sm:text-2xl">{project.tagline}</p>
        <div className="mt-9 flex flex-col justify-center gap-3 sm:flex-row">
          <ButtonLink href="/simulator/">Open the live viewer</ButtonLink>
          <ButtonLink href="#approach" variant="secondary">
            See how it works
          </ButtonLink>
          <ButtonLink href="#evaluation" variant="secondary">
            Evaluation and results
          </ButtonLink>
        </div>
      </div>

      <div className={`${CONTAINER} mt-14 sm:mt-20`}>
        <Figure
          eager
          src="/images/viewer-overview.jpg"
          alt="The 2.5D web viewer replaying an episode: a fire spreading over forested hills on a Lebanese terrain tile, with helicopters and crews"
          caption="The project's web viewer replaying a recorded episode on Lebanese tile bank_28: the nearest-flames baseline at T+2:30."
        />
        <div className="mt-14 sm:mt-20">
          <StatGrid stats={project.stats} />
        </div>
      </div>
    </section>
  );
}
