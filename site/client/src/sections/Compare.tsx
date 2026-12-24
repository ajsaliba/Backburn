import { useState } from "react";
import type { FireResponse, SiteContent } from "../../../shared/content";
import { ButtonLink, CONTAINER, SplitHeading } from "../components/ui";

/** 186 → "3 h 06 min". */
function hours(minutes: number): string {
  return `${Math.floor(minutes / 60)} h ${String(minutes % 60).padStart(2, "0")} min`;
}

function outcome(r: FireResponse): string {
  return r.outAfterMin === null ? "Still burning after 6 h" : `Out after ${hours(r.outAfterMin)}`;
}

/**
 * The same recorded fire under four responses. The four pictures share one camera, so choosing a response fades only the
 * burned area. The choices are native radio buttons: arrow keys, focus and screen readers work without extra code.
 */
export function Compare({ compare }: { compare: SiteContent["compare"] }) {
  const [chosen, setChosen] = useState(0);
  const worst = Math.max(...compare.responses.map((r) => r.burnedHa));
  const current = compare.responses[chosen];

  return (
    <section id="compare" aria-labelledby="compare-title" className="bg-surface">
      <div className={`${CONTAINER} py-24 sm:py-32 xl:py-40`}>
        <SplitHeading id="compare" title={compare.title} intro={compare.intro} />

        <div data-reveal className="mt-14 grid lg:grid-cols-12 xl:mt-20">
          <div className="relative overflow-hidden bg-panel lg:col-span-7 xl:col-span-8">
            <div className="relative aspect-[16/10] lg:aspect-auto lg:h-full lg:min-h-[36rem]">
              {compare.responses.map((r, i) => (
                <img
                  key={r.run}
                  src={`${r.image}-1600.avif`}
                  srcSet={`${r.image}-800.avif 800w, ${r.image}-1600.avif 1600w`}
                  sizes="(min-width: 1024px) 66vw, 100vw"
                  alt={i === chosen ? `Map of the fire's final outline with "${r.name}": ${r.burnedHa} hectares burned` : ""}
                  aria-hidden={i !== chosen}
                  loading="lazy"
                  width={1600}
                  height={1000}
                  className={`absolute inset-0 size-full object-cover transition-opacity duration-500 ease-out motion-reduce:transition-none ${i === chosen ? "opacity-100" : "opacity-0"}`}
                />
              ))}
            </div>
            <p aria-live="polite" className="console-dark flex flex-wrap items-baseline justify-between gap-x-6 gap-y-1 bg-bg px-5 py-4 lg:absolute lg:inset-x-0 lg:bottom-0 lg:bg-bg/90">
              <span className="text-3xl font-medium tracking-[-0.03em]">
                {current.burnedHa.toFixed(1)} <span className="text-lg tracking-normal text-muted">hectares burned</span>
              </span>
              <span className={`text-[17px] ${current.outAfterMin === null ? "text-warning" : "text-success"}`}>{outcome(current)}</span>
            </p>
          </div>

          <fieldset className="flex flex-col lg:col-span-5 xl:col-span-4">
            <legend className="sr-only">Choose a response</legend>
            {compare.responses.map((r, i) => {
              const on = i === chosen;
              return (
                <div key={r.run} className={`flex flex-1 flex-col justify-center border-b border-line-soft transition-colors ${on ? "bg-panel" : "hover:bg-panel/50"}`}>
                  <label className="press block cursor-pointer px-5 pt-5 pb-5 has-focus-visible:outline-2 has-focus-visible:-outline-offset-2 has-focus-visible:outline-(--focus) sm:px-7">
                    <input type="radio" name="response" className="sr-only" checked={on} onChange={() => setChosen(i)} />
                    <span className="flex items-baseline justify-between gap-4">
                      <span className="text-xl font-medium tracking-[-0.02em]">{r.name}</span>
                      <span className={on ? "text-fg" : "text-muted"}>{r.burnedHa.toFixed(1)} ha</span>
                    </span>
                    {/* Burned area next to the worst case, so the four rows can be read at a glance. */}
                    <span className="mt-3 block h-1 bg-panel-strong" aria-hidden="true">
                      <span className={`block h-full transition-colors ${on ? "bg-fire" : "bg-faint"}`} style={{ width: `${(100 * r.burnedHa) / worst}%` }} />
                    </span>
                    <span className="mt-3 block leading-relaxed text-muted">{r.body}</span>
                  </label>
                </div>
              );
            })}
            <div className="px-5 pt-6 sm:px-7">
              <ButtonLink href={`/simulator/?run=${current.run}`} className="w-full">Watch this replay</ButtonLink>
            </div>
          </fieldset>
        </div>

        <p data-reveal className="mt-12 max-w-3xl text-lg leading-relaxed">
          {compare.finding}{" "}
          <a href={compare.more.href} className="text-link">{compare.more.label}</a>
        </p>
      </div>
    </section>
  );
}
