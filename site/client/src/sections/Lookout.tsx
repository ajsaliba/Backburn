import type { SiteContent } from "../../../shared/content";
import { ButtonLink, CONTAINER, Photo } from "../components/ui";

/** The second product: the dashboard for training runs, with its public demo. */
export function Lookout({ lookout, href }: { lookout: SiteContent["lookout"]; href: string }) {
  return (
    <section id="lookout" aria-labelledby="lookout-title">
      <div className={`${CONTAINER} grid items-center gap-x-10 gap-y-12 py-24 sm:py-32 lg:grid-cols-12 xl:gap-x-16 xl:py-40`}>
        <div data-reveal className="lg:col-span-5">
          <h2 id="lookout-title" className="display text-balance">{lookout.title}</h2>
          <p className="mt-6 text-lg leading-relaxed text-muted sm:text-xl">{lookout.intro}</p>
          <ul className="mt-8 divide-y divide-line-soft border-y border-line-soft text-[17px]">
            {lookout.points.map((p) => (
              <li key={p} className="py-3.5">{p}</li>
            ))}
          </ul>
          <div className="mt-8">
            <ButtonLink href={href}>Open Lookout</ButtonLink>
          </div>
        </div>
        <a href={href} aria-label="Open the Lookout demo" data-reveal className="group block [--reveal-delay:80ms] lg:col-span-7">
          <Photo
            avif="/images/lookout"
            alt="The Lookout demo: three training computers with their progress, the time left and recent events"
            width={1800}
            height={927}
            sizes="(min-width: 1024px) 58vw, 100vw"
          />
        </a>
      </div>
    </section>
  );
}
