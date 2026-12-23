import type { SiteContent } from "../../../shared/content";
import { ButtonLink, CONTAINER, PlayIcon } from "../components/ui";
import { useHeroClip } from "../useHeroClip";

/** The recorded episode the hero picture and clip come from; the link opens the simulator on the clip's last moment. */
const HERO_EPISODE = "/simulator/?run=chouf_01_r167c152k0_nearest_s13&t=345";

/**
 * The hero picture as AVIF at three widths (a third of the JPEG's size or less, D260); browsers without AVIF get the
 * JPEG. `sizes` follows MAP_FRAME: the full screen width, 145 % of it from 1024 px. scripts/prerender.mjs preloads the
 * same set, so it is exported.
 */
export const HERO_IMAGE = {
  jpeg: "/images/hero-map.jpg",
  avifSrcSet: "/images/hero-map-800.avif 800w, /images/hero-map-1400.avif 1400w, /images/hero-map-2000.avif 2000w",
  sizes: "(min-width: 1024px) 145vw, 100vw",
};

/** From 1024 px the picture is wider than the screen and starts at the left edge: that moves the fire out from under the headline. */
const MAP_FRAME = "absolute inset-y-0 left-0 -z-20 h-full w-full max-w-none object-cover lg:w-[145%]";

/**
 * The first screen, edge to edge under the see-through header: the simulator's map with the commander's 8 × 8 sector
 * grid, and on a large screen a recorded fire spreading across it. The headline leads the entrance (index.css, `.enter`).
 */
export function Hero({ project }: { project: SiteContent["project"] }) {
  const clip = useHeroClip();

  return (
    <section id="top" className="console-dark relative isolate flex min-h-svh flex-col overflow-hidden bg-bg">
      <picture>
        <source type="image/avif" srcSet={HERO_IMAGE.avifSrcSet} sizes={HERO_IMAGE.sizes} />
        <img
          src={HERO_IMAGE.jpeg}
          alt="The simulator's 3D map of the Chouf terrain: a burned perimeter on a forested ridge, engine crews at the fire, helicopters at their base and the commander's sector grid laid over the ground"
          width={1600}
          height={900}
          className={MAP_FRAME}
        />
      </picture>
      {clip.enabled && (
        <video
          ref={clip.videoRef}
          src="/video/hero-fire.webm"
          muted
          playsInline
          preload="auto"
          aria-hidden="true"
          onCanPlay={clip.onCanPlay}
          onEnded={clip.onEnded}
          onSeeked={clip.onSeeked}
          className={`${MAP_FRAME} transition-opacity duration-700 ${clip.visible ? "opacity-100" : "opacity-0"}`}
        />
      )}
      <div className="map-scrim absolute inset-0 -z-10" aria-hidden="true" />

      <div className={`${CONTAINER} flex flex-1 flex-col pt-28 pb-8 sm:pb-12`}>
        <div className="flex flex-1 items-center">
          <h1 className="enter display-hero max-w-[15em] text-balance [--enter-ms:800ms] [--enter-y:24px]">{project.title}</h1>
        </div>

        <div className="flex flex-col-reverse gap-8 lg:flex-row lg:items-end lg:justify-between">
          {/* The episode readout: the clock and the heat bar (ember → yellow) follow the clip. Anything that keeps moving gets a pause button. */}
          <div className="enter relative flex shrink-0 items-center gap-3 self-start pb-2.5 [--enter-delay:420ms] [--enter-ms:500ms] lg:self-end">
            {clip.enabled ? (
              <button
                type="button"
                onClick={clip.toggle}
                aria-label={clip.paused ? "Play the fire animation" : "Pause the fire animation"}
                className="flex size-9 items-center justify-center border border-line text-fg transition hover:border-fg active:scale-95"
              >
                {clip.paused ? (
                  <PlayIcon className="size-3" />
                ) : (
                  <svg viewBox="0 0 24 24" className="size-3" fill="currentColor" aria-hidden="true">
                    <rect x="6" y="4.5" width="4" height="15" rx="1" />
                    <rect x="14" y="4.5" width="4" height="15" rx="1" />
                  </svg>
                )}
              </button>
            ) : (
              <span className="flex size-9 items-center justify-center border border-line text-fg" aria-hidden="true">
                <PlayIcon className="size-3" />
              </span>
            )}
            <a href={HERO_EPISODE} className="block transition-opacity hover:opacity-80">
              {/* An incident-feed line (V7, D205): the dot pulses only while the clip plays; the clock is a mono readout. */}
              <span className="flex items-center gap-2 text-[13px] font-medium">
                <span className={`live-dot size-1.5 rounded-full bg-fire ${clip.enabled && !clip.paused ? "is-live" : ""}`} aria-hidden="true" />
                <span className="kicker text-[11px] text-accent-ink">Replay</span>
                Recorded episode · <span ref={clip.clockRef} className="font-mono">{clip.finalClock}</span>
              </span>
              <span className="block text-[13px] text-muted">Chouf · nearest flames · 8 × 8 sectors</span>
            </a>
            <span className="absolute inset-x-0 bottom-0 h-px bg-line" aria-hidden="true" />
            <span ref={clip.barRef} className="heat-line absolute inset-x-0 bottom-0 h-0.5 origin-left" aria-hidden="true" />
          </div>

          <div className="lg:w-[25rem]">
            <p className="enter text-lg leading-snug font-medium [--enter-delay:140ms] [--enter-y:12px] sm:text-xl">{project.tagline}</p>
            <div className="enter mt-6 flex flex-col gap-3 [--enter-delay:240ms] [--enter-ms:550ms] [--enter-y:8px] sm:flex-row sm:flex-wrap">
              <ButtonLink href="/simulator/" className="w-full sm:w-auto">
                Launch simulator
              </ButtonLink>
              <ButtonLink href={project.lookout} variant="secondary" className="w-full sm:w-auto">
                Open Lookout
              </ButtonLink>
            </div>
          </div>
        </div>
      </div>
    </section>
  );
}
