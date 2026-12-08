import type { ReactNode } from "react";
import type { SiteContent } from "../../../shared/content";
import { ButtonLink, Cell, Figure, Panels, Pill, PlayIcon, Point, Section } from "../components/ui";

/** Unit symbols, drawn and coloured like the viewer's roster (web/src/components/icons.tsx). */
const UNIT_ICON: Record<string, { color: string; shape: ReactNode }> = {
  Helicopter: {
    color: "text-warning",
    shape: (
      <>
        <path d="M3 5h14M10 5v3" />
        <path d="M6 13a4 4 0 0 1 4-4h3a4 4 0 0 1 0 8H8a2 2 0 0 1-2-2z" />
        <path d="M17 12h4M21 10v4M8 17v2M14 17v2M6 19h10" />
      </>
    ),
  },
  "Engine crew": {
    color: "text-danger",
    shape: (
      <>
        <path d="M2 7h11v9H2zM13 10h4l3 3v3h-7z" />
        <circle cx="6" cy="17.5" r="1.8" />
        <circle cx="16.5" cy="17.5" r="1.8" />
      </>
    ),
  },
  "Hand crew": {
    color: "text-accent-ink",
    shape: (
      <>
        <circle cx="10" cy="5" r="2.2" />
        <path d="M10 8v7M10 15l-3 6M10 15l3 6M6 12l4-2 4 2" />
        <path d="M14 12l5-7M17 3l4 3" />
      </>
    ),
  },
  Drone: {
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

/** The simulator published with the site (/simulator/): open it, or jump straight into one recorded episode. */
function LiveViewer({ live, lookout }: { live: SiteContent["simulator"]["live"]; lookout: string }) {
  return (
    <div className="grid gap-12 lg:grid-cols-12 lg:gap-16">
      <a href={live.href} className="group block lg:col-span-7" aria-label="Launch simulator">
        <Figure
          src="/images/viewer-live.jpg"
          alt="The simulator console: a fire on a forested Lebanese ridge in the 3D map, with the situation readouts, the unit roster, the timeline and the charts around it"
          caption="The console as it opens in your browser: timeline, wind, burned area and every unit."
        />
      </a>

      <div data-reveal className="lg:col-span-5">
        <h3 className="text-[2rem] leading-tight tracking-[-0.03em] sm:text-[2.5rem]">{live.title}</h3>
        <p className="mt-4 text-[17px] leading-relaxed text-muted">{live.body}</p>
        <div className="mt-6 flex flex-col gap-3 sm:flex-row">
          <ButtonLink href={live.href}>Launch simulator</ButtonLink>
          <ButtonLink href={lookout} variant="secondary">Open Lookout</ButtonLink>
        </div>

        <ul className="mt-10 divide-y divide-line-soft border-y border-line-soft">
          {live.episodes.map((e) => {
            const [tile, policy] = e.label.split(" · ");
            return (
              <li key={e.href}>
                <a href={e.href} className="group flex min-h-13 items-center gap-3.5 py-2 transition-colors hover:text-accent-ink">
                  <PlayIcon className="size-3 shrink-0 text-accent-ink transition-transform duration-200 group-hover:translate-x-0.5" />
                  <span className="text-[17px] font-medium">{tile}</span>
                  <span className="ml-auto text-muted">{policy}</span>
                </a>
              </li>
            );
          })}
        </ul>
        <p className="mt-5 text-sm leading-relaxed text-muted">{live.note}</p>
      </div>
    </div>
  );
}

export function Simulator({ simulator, lookout }: { simulator: SiteContent["simulator"]; lookout: string }) {
  return (
    <Section
      id="simulator"
      title="A fire model you can check line by line"
      intro="The fire spreads on a window of real terrain centred on the ignition. Physics advances every minute; the commander decides every five."
    >
      <LiveViewer live={simulator.live} lookout={lookout} />

      <div className="mt-24 grid gap-x-16 gap-y-10 md:grid-cols-2 xl:mt-32">
        {simulator.physics.map((p, i) => (
          <div data-reveal key={p.title}>
            <Point index={i + 1} title={p.title} body={p.body} />
          </div>
        ))}
      </div>

      <div className="mt-24 xl:mt-32">
        <div data-reveal className="mx-auto max-w-3xl text-center">
          <h3 className="text-[2rem] leading-tight tracking-[-0.03em] sm:text-[2.5rem]">The units are scripts, not learners</h3>
          <p className="mt-4 text-lg leading-relaxed text-muted">
            The commander gives each unit a sector and a mode. The unit's script does the rest: route, timing, water, fuel and safety.
          </p>
        </div>
        <Panels className="mt-14 md:grid-cols-2 xl:grid-cols-4">
          {simulator.units.map((u) => (
            <Cell key={u.name} rows={3}>
              <div className="flex items-center gap-3">
                <UnitIcon name={u.name} />
                <h4 className="text-2xl">{u.name}</h4>
                <span className="ml-auto font-mono text-sm text-muted">{u.count}</span>
              </div>
              <div className="mt-5 flex flex-wrap gap-1.5">
                {u.modes.map((m) => (
                  <Pill key={m}>{m}</Pill>
                ))}
              </div>
              <p className="mt-4 text-[17px] leading-relaxed text-muted">{u.body}</p>
            </Cell>
          ))}
        </Panels>
      </div>

      <div data-reveal className="mx-auto mt-14 max-w-3xl border-t border-line-soft pt-6">
        <p className="mb-2 text-sm font-medium text-muted">Viewer controls</p>
        <ul className="grid gap-x-10 gap-y-1.5 text-[15px] leading-relaxed text-muted sm:grid-cols-2">
          {simulator.live.controls.map((c) => (
            <li key={c}>{c}</li>
          ))}
        </ul>
      </div>
    </Section>
  );
}
