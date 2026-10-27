import type { SiteContent } from "../../../shared/content";
import { ButtonLink, Card, Figure, Pill, Point, Section, StatGrid } from "../components/ui";

/** The 3D viewer published with the site (/simulator/): open it, or jump straight into one recorded episode. */
function LiveViewer({ live }: { live: SiteContent["simulator"]["live"] }) {
  return (
    <div className="grid items-center gap-10 rounded-[24px] bg-panel p-6 sm:p-10 lg:grid-cols-[1fr_1.15fr] lg:gap-14">
      <div>
        <h3 className="text-3xl leading-tight sm:text-4xl">{live.title}</h3>
        <p className="mt-4 leading-relaxed text-muted">{live.body}</p>
        <div className="mt-7">
          <ButtonLink href={live.href}>Open the live viewer</ButtonLink>
        </div>
        <p className="mt-8 text-sm font-medium text-faint">Or start with an episode</p>
        <ul className="mt-3 flex flex-wrap gap-2">
          {live.episodes.map((e) => (
            <li key={e.href}>
              <a href={e.href} className="inline-flex rounded-full border border-line bg-surface px-3.5 py-1.5 text-sm hover:bg-panel-strong">
                {e.label}
              </a>
            </li>
          ))}
        </ul>
        <ul className="mt-7 space-y-1.5 text-sm text-muted">
          {live.controls.map((c) => (
            <li key={c}>· {c}</li>
          ))}
        </ul>
        <p className="mt-6 text-sm leading-relaxed text-faint">{live.note}</p>
      </div>
      <a href={live.href} className="block rounded-[20px] transition hover:opacity-90" aria-label="Open the live viewer">
        <Figure
          src="/images/viewer-live.jpg"
          alt="The live 3D viewer: a fire on a forested Lebanese hillside with roads, villages, helicopters and engine crews, and the side panel with burned area and resources"
          caption="The viewer as it opens in your browser: timeline, wind, burned area, and every helicopter and engine crew."
        />
      </a>
    </div>
  );
}

export function Simulator({ simulator }: { simulator: SiteContent["simulator"] }) {
  return (
    <Section
      id="simulator"
      eyebrow="Simulator"
      title="A fire model you can check line by line"
      intro="The fire spreads on a window of real terrain centred on the ignition. Physics advances every minute; the commander decides every five."
    >
      <LiveViewer live={simulator.live} />

      <div className="mt-20">
        <StatGrid compact stats={simulator.facts} columns="grid-cols-2 md:grid-cols-3 lg:grid-cols-6" />
      </div>

      <div className="mt-20 grid gap-12 lg:grid-cols-[1fr_1.1fr] lg:gap-16">
        <div className="space-y-9">
          {simulator.physics.map((p, i) => (
            <Point key={p.title} index={i + 1} title={p.title} body={p.body} />
          ))}
        </div>
        <div className="grid gap-8">
          <Figure
            src="/images/viewer-fire.jpg"
            alt="Close-up of the fire front: burned ground and smouldering cells next to village houses"
            caption="Fire close-up: burned ground and smouldering cells around village houses."
          />
          <Figure
            src="/images/viewer-top.jpg"
            alt="Top-down view of the Chouf tile with the fire running north-west"
            caption="Top view of Chouf, north up: the fire runs north-west under a south-east wind."
          />
        </div>
      </div>

      <div className="mt-20">
        <h3 className="text-3xl">The units are scripts, not learners</h3>
        <p className="mt-3 max-w-2xl leading-relaxed text-muted">
          The commander gives each unit a sector and a mode. The unit's script does the rest: route, timing, water, fuel and safety.
        </p>
        <div className="mt-8 grid gap-4 md:grid-cols-3">
          {simulator.units.map((u) => (
            <Card key={u.name} rows={3}>
              <div className="flex items-baseline justify-between">
                <h4 className="font-serif text-2xl">{u.name}</h4>
                <span className="text-sm text-faint">{u.count}</span>
              </div>
              <div className="mt-4 flex flex-wrap gap-1.5">
                {u.modes.map((m) => (
                  <Pill key={m}>{m}</Pill>
                ))}
              </div>
              <p className="mt-5 leading-relaxed text-muted">{u.body}</p>
            </Card>
          ))}
        </div>
      </div>
    </Section>
  );
}
