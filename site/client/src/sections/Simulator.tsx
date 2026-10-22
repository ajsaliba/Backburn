import type { SiteContent } from "../../../shared/content";
import { Card, Figure, Pill, Point, Section, StatGrid } from "../components/ui";

export function Simulator({ simulator }: { simulator: SiteContent["simulator"] }) {
  return (
    <Section
      id="simulator"
      eyebrow="Simulator"
      title="A fire model you can check line by line"
      intro="The fire spreads on a window of real terrain centred on the ignition. Physics advances every minute; the commander decides every five."
    >
      <StatGrid compact stats={simulator.facts} columns="grid-cols-2 md:grid-cols-3 lg:grid-cols-6" />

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
