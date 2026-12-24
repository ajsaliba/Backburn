import type { ReactNode } from "react";
import type { SiteContent, Step } from "../../../shared/content";
import { ButtonLink, CONTAINER, Photo, SplitHeading } from "../components/ui";

/** Unit symbols, drawn and coloured like the viewer's roster (web/src/components/icons.tsx). */
const UNIT_ICON: Record<string, { color: string; shape: ReactNode }> = {
  Helicopters: {
    color: "text-warning",
    shape: (
      <>
        <path d="M3 5h14M10 5v3" />
        <path d="M6 13a4 4 0 0 1 4-4h3a4 4 0 0 1 0 8H8a2 2 0 0 1-2-2z" />
        <path d="M17 12h4M21 10v4M8 17v2M14 17v2M6 19h10" />
      </>
    ),
  },
  "Engine crews": {
    color: "text-danger",
    shape: (
      <>
        <path d="M2 7h11v9H2zM13 10h4l3 3v3h-7z" />
        <circle cx="6" cy="17.5" r="1.8" />
        <circle cx="16.5" cy="17.5" r="1.8" />
      </>
    ),
  },
  "Hand crews": {
    color: "text-accent-ink",
    shape: (
      <>
        <circle cx="10" cy="5" r="2.2" />
        <path d="M10 8v7M10 15l-3 6M10 15l3 6M6 12l4-2 4 2" />
        <path d="M14 12l5-7M17 3l4 3" />
      </>
    ),
  },
  Drones: {
    color: "text-info",
    shape: (
      <>
        <rect x="9.5" y="10" width="5" height="4" rx="1" />
        <path d="M9.5 10L6 6.5M14.5 10L18 6.5M9.5 14L6 17.5M14.5 14L18 17.5" />
        <circle cx="5" cy="5.5" r="2.2" />
        <circle cx="19" cy="5.5" r="2.2" />
        <circle cx="5" cy="18.5" r="2.2" />
        <circle cx="19" cy="18.5" r="2.2" />
      </>
    ),
  },
};

function UnitIcon({ name }: { name: string }) {
  const icon = UNIT_ICON[name];
  return (
    <svg viewBox="0 0 24 24" className={`size-8 shrink-0 ${icon?.color ?? "text-muted"}`} fill="none" stroke="currentColor" strokeWidth={1.5} strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      {icon?.shape}
    </svg>
  );
}

function FeatureText({ feature }: { feature: Step }) {
  return (
    <div className="max-w-xl">
      <h3 className="text-2xl leading-tight sm:text-[2rem] sm:tracking-[-0.03em]">{feature.title}</h3>
      <p className="mt-3 text-[17px] leading-relaxed text-muted">{feature.body}</p>
    </div>
  );
}

/** The simulator as a visitor meets it: the console, three things to do with it, and the fleet it commands. */
export function Simulator({ simulator, lookout }: { simulator: SiteContent["simulator"]; lookout: string }) {
  const [fire, crew, why] = simulator.features;
  return (
    <section id="simulator" aria-labelledby="simulator-title">
      <div className={`${CONTAINER} py-24 sm:py-32 xl:py-40`}>
        <SplitHeading id="simulator" title={simulator.title} intro={simulator.intro}>
          <ButtonLink href="/simulator/">Launch simulator</ButtonLink>
          <ButtonLink href={lookout} variant="secondary">Open Lookout</ButtonLink>
        </SplitHeading>

        <a href="/simulator/" aria-label="Launch simulator" className="group mt-14 block xl:mt-20">
          <Photo
            avif="/images/simulator-console"
            alt="The simulator during a fire in Chouf: the 3D map with crews around the fire, the clock, wind and burned area above it, and the list of units on the left"
            width={1600}
            height={1000}
            sizes="(min-width: 1680px) 1536px, 100vw"
          />
        </a>

        <div className="mt-20 grid gap-x-10 gap-y-16 lg:grid-cols-12 xl:mt-28 xl:gap-x-16">
          <div data-reveal className="lg:col-span-6">
            <Photo
              src="/images/viewer-fire.jpg"
              alt="Close view of a fire burning through scrub and trees on a hillside in Bentael"
              width={1720}
              height={1041}
              className="aspect-[16/10]"
            />
            <div className="mt-6"><FeatureText feature={fire} /></div>
          </div>
          <div data-reveal className="[--reveal-delay:80ms] lg:col-span-6">
            <Photo
              src="/images/viewer-follow-heli.jpg"
              alt="The simulator following a helicopter on its way to the fire"
              width={1600}
              height={1000}
              className="aspect-[16/10]"
            />
            <div className="mt-6"><FeatureText feature={crew} /></div>
          </div>
          <div data-reveal className="grid items-center gap-x-10 gap-y-6 lg:col-span-12 lg:grid-cols-12 xl:gap-x-16">
            <div className="lg:col-span-5"><FeatureText feature={why} /></div>
            <Photo
              avif="/images/simulator-brain"
              alt="Brain mode beside the map: a list of every unit with its order and the commander's confidence in it"
              width={2400}
              height={1350}
              sizes="(min-width: 1024px) 58vw, 100vw"
              className="order-first lg:order-none lg:col-span-7"
            />
          </div>
        </div>

        <div className="mt-24 grid gap-x-10 gap-y-8 lg:grid-cols-12 xl:mt-32 xl:gap-x-16">
          <h3 data-reveal className="text-[2rem] leading-tight tracking-[-0.03em] sm:text-[2.5rem] lg:col-span-4">{simulator.fleetTitle}</h3>
          <ul data-reveal className="divide-y divide-line-soft border-y border-line-soft lg:col-span-8">
            {simulator.fleet.map((u) => (
              <li key={u.name} className="grid grid-cols-[2rem_1fr_auto] items-center gap-x-5 gap-y-1.5 py-5 sm:grid-cols-[2rem_11rem_1fr_auto]">
                <UnitIcon name={u.name} />
                <h4 className="text-xl">{u.name}</h4>
                <p className="col-span-2 col-start-2 row-start-2 text-[17px] leading-relaxed text-muted sm:col-span-1 sm:col-start-3 sm:row-start-1">{u.body}</p>
                <span className="text-xl font-medium sm:col-start-4">
                  <span className="sr-only">Units: </span>
                  {u.count}
                </span>
              </li>
            ))}
          </ul>
        </div>
      </div>
    </section>
  );
}
