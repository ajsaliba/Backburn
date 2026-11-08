import type { CSSProperties } from "react";
import type { SiteContent } from "../../../shared/content";
import { Checks, CONTAINER, Statement } from "../components/ui";
import { useStickySteps } from "../useStickySteps";

interface Layer {
  title: string;
  body: string;
  rows: string[];
  image: string;
  alt: string;
  caption: string;
}

/** The five layers, each with the picture and the facts that belong to it. Every string comes from the content file. */
function layers(c: SiteContent): Layer[] {
  const [terrain, fire, units, commander, evaluation] = c.pipeline;
  const fact = (s: { value: string; label: string }) => `${s.value} ${s.label}`;
  return [
    {
      ...terrain,
      rows: c.simulator.facts.slice(0, 3).map(fact),
      image: "/images/viewer-terrain.jpg",
      alt: "Top-down view of the Chouf terrain tile before the fire: forest, grass, roads and villages",
      caption: "Chouf before ignition, north up.",
    },
    {
      ...fire,
      rows: c.simulator.physics.map((p) => p.title),
      image: "/images/viewer-fire.jpg",
      alt: "Close-up of a young fire front at the edge of a forest, with a column of smoke rising from it",
      caption: "Fire close-up on Bentael at T+0:42.",
    },
    {
      ...units,
      rows: c.simulator.units.map((u) => `${u.name} ${u.count}`),
      image: "/images/viewer-follow-heli.jpg",
      alt: "The simulator console following a helicopter on a drop order over the fire",
      caption: "Following helicopter 1 on a DROP order, drawn at true size.",
    },
    {
      ...commander,
      rows: c.simulator.facts.slice(3).map(fact),
      image: "/images/hero-map.jpg",
      alt: "The commander's 8 × 8 sector grid laid over the Chouf terrain, with the burned perimeter in the middle",
      caption: "The commander's 8 × 8 sectors over Chouf at T+5:45.",
    },
    {
      ...evaluation,
      rows: c.evaluation.metrics.slice(0, 3),
      image: "/images/viewer-do-nothing.jpg",
      alt: "Top-down view of Chouf at the end of the do-nothing baseline: the fire burns with no response",
      caption: "The do-nothing baseline on Chouf at T+5:45.",
    },
  ];
}

/**
 * The pipeline as a pinned section (from 1024 px): the picture and the list stay on screen while the page scrolls, and
 * each layer opens in turn. On a phone it is a plain sequence of picture, title and text.
 */
export function Approach({ content }: { content: SiteContent }) {
  const steps = layers(content);
  const { sectionRef, active, goTo } = useStickySteps(steps.length);

  return (
    <section id="approach" aria-labelledby="approach-title" className="bg-surface">
      <div className={`${CONTAINER} pt-24 pb-16 sm:pt-32 xl:pt-40 xl:pb-24`}>
        <Statement
          id="approach"
          title="From real terrain to a tested commander"
          intro="Five layers, each built and tested on its own. Only the commander learns; everything below it is physics and scripts."
        />
      </div>

      <div ref={sectionRef} style={{ "--steps": steps.length } as CSSProperties} className="lg:grid lg:h-[calc(var(--steps)*85vh)] lg:grid-cols-2">
        <div className="sticky top-0 hidden h-screen overflow-hidden lg:block">
          {steps.map((s, i) => (
            <figure key={s.title} className={`absolute inset-0 transition-opacity duration-500 motion-reduce:transition-none ${i === active ? "opacity-100" : "opacity-0"}`}>
              <img src={s.image} alt={s.alt} loading="lazy" className="size-full object-cover" />
              <figcaption className="console-dark absolute bottom-6 left-6 bg-bg/80 px-2.5 py-1 text-[13px]">{s.caption}</figcaption>
            </figure>
          ))}
        </div>

        <ol className="lg:sticky lg:top-0 lg:flex lg:h-screen lg:flex-col lg:justify-center lg:pt-20 lg:pr-[72px] lg:pl-16">
          {steps.map((s, i) => {
            const open = i === active;
            return (
              <li key={s.title} aria-current={open ? "step" : undefined} className="px-5 pb-16 sm:px-8 lg:px-0 lg:pb-0">
                {/* Phone: the picture is part of the sequence. */}
                <img src={s.image} alt={s.alt} loading="lazy" width={1600} height={1000} className="mb-6 aspect-[16/10] w-full object-cover lg:hidden" />
                <h3 className={`text-[2rem] leading-tight tracking-[-0.03em] sm:text-[2.5rem] short:text-[1.75rem] ${open ? "lg:border-t lg:border-line lg:pt-5 short:pt-3" : ""}`}>
                  {/* A plain title on a phone; from 1024 px a button that scrolls to this step. */}
                  <span className="lg:hidden">{s.title}</span>
                  <button
                    type="button"
                    onClick={() => goTo(i)}
                    className={`hidden w-full py-2.5 text-left font-medium tracking-[inherit] transition-colors duration-300 lg:block short:py-1 ${open ? "" : "cursor-pointer text-faint hover:text-fg"}`}
                  >
                    {s.title}
                  </button>
                </h3>
                {/* From 1024 px a closed step has no height: the grid row animates between 0fr and 1fr. */}
                <div className={`grid transition-[grid-template-rows] duration-500 ease-out motion-reduce:transition-none ${open ? "lg:grid-rows-[1fr]" : "lg:grid-rows-[0fr]"}`}>
                  <div className="overflow-hidden">
                    <p className="mt-2 max-w-xl text-lg leading-snug short:mt-1 short:text-base">{s.body}</p>
                    <div className="mt-5 pb-5 short:mt-3 short:pb-3 short:[&_li]:py-2.5">
                      <Checks items={s.rows} />
                    </div>
                  </div>
                </div>
              </li>
            );
          })}
        </ol>
      </div>
    </section>
  );
}
