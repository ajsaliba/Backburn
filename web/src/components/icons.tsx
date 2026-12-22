// Small inline SVG icon set (stroke icons on a 24×24 grid) — no icon library to download.

import type { SVGProps } from "react";

type IconProps = SVGProps<SVGSVGElement> & { size?: number };

function Svg({ size = 16, children, ...rest }: IconProps & { children: React.ReactNode }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={1.8} strokeLinecap="round" strokeLinejoin="round" aria-hidden {...rest}>
      {children}
    </svg>
  );
}

export const IconPlay = (p: IconProps) => (
  <Svg {...p}>
    <path d="M7 4.5v15l12-7.5z" fill="currentColor" stroke="none" />
  </Svg>
);
export const IconPause = (p: IconProps) => (
  <Svg {...p}>
    <rect x="6" y="4.5" width="4" height="15" rx="1" fill="currentColor" stroke="none" />
    <rect x="14" y="4.5" width="4" height="15" rx="1" fill="currentColor" stroke="none" />
  </Svg>
);
export const IconStepBack = (p: IconProps) => (
  <Svg {...p}>
    <path d="M18 6l-8 6 8 6V6z" />
    <path d="M6 6v12" />
  </Svg>
);
export const IconStepForward = (p: IconProps) => (
  <Svg {...p}>
    <path d="M6 6l8 6-8 6V6z" />
    <path d="M18 6v12" />
  </Svg>
);
export const IconRestart = (p: IconProps) => (
  <Svg {...p}>
    <path d="M4 12a8 8 0 1 0 2.5-5.8" />
    <path d="M4 4v4h4" />
  </Svg>
);
export const IconFlame = (p: IconProps) => (
  <Svg {...p}>
    <path d="M12 21c-3.9 0-7-2.8-7-6.6 0-3 1.8-5.1 3.6-6.9.4 1.6 1.3 2.8 2.4 3.4C11 7.7 12.4 5 15 3c-.3 3 1 4.8 2.3 6.4C18.4 10.8 19 12.4 19 14.4 19 18.2 15.9 21 12 21z" />
  </Svg>
);
export const IconMap = (p: IconProps) => (
  <Svg {...p}>
    <path d="M9 4L3 6.5v13.5l6-2.5 6 2.5 6-2.5V4l-6 2.5z" />
    <path d="M9 4v13.5M15 6.5V20" />
  </Svg>
);
export const IconCompass = (p: IconProps) => (
  <Svg {...p}>
    <path d="M12 3l3.5 9H8.5z" fill="#ff6a1a" stroke="#ff6a1a" />
    <path d="M12 21l-3.5-9h7z" />
  </Svg>
);
export const IconHelp = (p: IconProps) => (
  <Svg {...p}>
    <circle cx="12" cy="12" r="9" />
    <path d="M9.5 9.5a2.5 2.5 0 1 1 3.5 2.3c-.6.3-1 .9-1 1.6v.6" />
    <circle cx="12" cy="17" r=".6" fill="currentColor" />
  </Svg>
);
export const IconLayers = (p: IconProps) => (
  <Svg {...p}>
    <path d="M12 3l9 5-9 5-9-5z" />
    <path d="M3 13l9 5 9-5" />
  </Svg>
);
export const IconClose = (p: IconProps) => (
  <Svg {...p}>
    <path d="M6 6l12 12M18 6L6 18" />
  </Svg>
);
export const IconTarget = (p: IconProps) => (
  <Svg {...p}>
    <circle cx="12" cy="12" r="7" />
    <circle cx="12" cy="12" r="2" fill="currentColor" />
    <path d="M12 2v3M12 19v3M2 12h3M19 12h3" />
  </Svg>
);
export const IconDroplet = (p: IconProps) => (
  <Svg {...p}>
    <path d="M12 3s6 6.5 6 11a6 6 0 0 1-12 0c0-4.5 6-11 6-11z" />
  </Svg>
);
export const IconHeli = (p: IconProps) => (
  <Svg {...p}>
    <path d="M3 5h14M10 5v3" />
    <path d="M6 13a4 4 0 0 1 4-4h3a4 4 0 0 1 0 8H8a2 2 0 0 1-2-2z" />
    <path d="M17 12h4M21 10v4M8 17v2M14 17v2M6 19h10" />
  </Svg>
);
export const IconTruck = (p: IconProps) => (
  <Svg {...p}>
    <path d="M2 7h11v9H2zM13 10h4l3 3v3h-7z" />
    <circle cx="6" cy="17.5" r="1.8" />
    <circle cx="16.5" cy="17.5" r="1.8" />
  </Svg>
);
export const IconCrew = (p: IconProps) => (
  <Svg {...p}>
    <circle cx="8" cy="6" r="2.2" />
    <circle cx="16" cy="6" r="2.2" />
    <path d="M4.5 20v-6a3.5 3.5 0 0 1 7 0v6M12.5 20v-6a3.5 3.5 0 0 1 7 0v6" />
  </Svg>
);
export const IconDrone = (p: IconProps) => (
  <Svg {...p}>
    <rect x="9.5" y="10" width="5" height="4" rx="1" />
    <path d="M9.5 10L6 6.5M14.5 10L18 6.5M9.5 14L6 17.5M14.5 14L18 17.5" />
    <circle cx="5" cy="5.5" r="2.2" />
    <circle cx="19" cy="5.5" r="2.2" />
    <circle cx="5" cy="18.5" r="2.2" />
    <circle cx="19" cy="18.5" r="2.2" />
  </Svg>
);
export const IconSun = (p: IconProps) => (
  <Svg {...p}>
    <circle cx="12" cy="12" r="4" />
    <path d="M12 2v2M12 20v2M2 12h2M20 12h2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4" />
  </Svg>
);
export const IconMoon = (p: IconProps) => (
  <Svg {...p}>
    <path d="M20 14.5A8 8 0 0 1 9.5 4a8 8 0 1 0 10.5 10.5z" />
  </Svg>
);
export const IconArrowRight = (p: IconProps) => (
  <Svg {...p}>
    <path d="M5 12h14M13 6l6 6-6 6" />
  </Svg>
);
/** Live: a dot sending rings. */
export const IconLive = (p: IconProps) => (
  <Svg {...p}>
    <circle cx="12" cy="12" r="2.2" fill="currentColor" stroke="none" />
    <path d="M7.8 16.2a6 6 0 0 1 0-8.4M16.2 7.8a6 6 0 0 1 0 8.4M4.9 19.1a10 10 0 0 1 0-14.2M19.1 4.9a10 10 0 0 1 0 14.2" />
  </Svg>
);
export const IconChart = (p: IconProps) => (
  <Svg {...p}>
    <path d="M4 19h16M6 15l4-5 3 3 5-7" />
  </Svg>
);
export const IconChevron = (p: IconProps) => (
  <Svg {...p}>
    <path d="M6 9l6 6 6-6" />
  </Svg>
);
/** Widen the console panel (arrows apart) — V6b. */
export const IconWiden = (p: IconProps) => (
  <Svg {...p}>
    <path d="M4 12h16M8 8l-4 4 4 4M16 8l4 4-4 4" />
  </Svg>
);
/** Narrow the console panel (arrows together) — V6b. */
export const IconNarrow = (p: IconProps) => (
  <Svg {...p}>
    <path d="M3 12h6M15 12h6M6 9l3 3-3 3M18 9l-3 3 3 3" />
  </Svg>
);

/** One flame of the project mark (the old single-flame shape); Logo narrows, leans and mirrors it. */
const FLAME =
  "M16 4.5C17.6 8.6 22.5 11.4 22.5 16.6a6.5 6.5 0 0 1-13 0c0-2.8 1.3-4.6 2.8-6.1.2 2 1.1 3.2 2.3 3.6-.4-3.4.2-6.4 1.4-9.6z";

/**
 * The project mark, the same as the website's (site/client/src/components/Header.tsx `Logo`, D141; Backburn mark
 * D255): two amber flames leaning in until their tips meet (a backburn meeting the main fire), standing on a
 * containment line. Each flame is the old single-flame shape, narrowed and leaned; the right one is its mirror. Same
 * shapes as the favicon in index.html and the site's favicon.svg; change all of them together.
 */
export function Logo({ className = "", rail = false }: { className?: string; rail?: boolean }) {
  // rail (V6b): the mark stands centred over the console rail and the name starts on the panel / status cards' left
  // edge, so the top bar sits on the same grid as everything under it.
  return (
    <span className={`flex items-center ${rail ? "" : "gap-2.5"} ${className}`}>
      <svg
        viewBox="4 3.5 24 24"
        className="size-7 shrink-0"
        style={rail ? { marginLeft: "calc(var(--edge) + (var(--rail-w) - 1.75rem) / 2)", marginRight: "calc((var(--rail-w) - 1.75rem) / 2 + var(--edge))" } : undefined}
        aria-hidden="true"
      >
        <g fill="var(--fire)">
          <path transform="translate(9.2 23.4) skewX(-22.2) scale(.615 .9) translate(-16 -23.1)" d={FLAME} />
          <path transform="translate(22.8 23.4) skewX(22.2) scale(-.615 .9) translate(-16 -23.1)" d={FLAME} />
        </g>
        <path d="M7 26.5h18" stroke="var(--fire)" strokeWidth={1.8} strokeLinecap="round" />
      </svg>
      <span className="whitespace-nowrap text-[20px] font-medium tracking-[-0.03em]">Backburn</span>
    </span>
  );
}
/** Brain mode (D241): a small network, three layers of nodes. */
export const IconBrain = (p: IconProps) => (
  <Svg {...p}>
    <circle cx="5" cy="7" r="1.8" />
    <circle cx="5" cy="17" r="1.8" />
    <circle cx="12" cy="5" r="1.8" />
    <circle cx="12" cy="12" r="1.8" />
    <circle cx="12" cy="19" r="1.8" />
    <circle cx="19" cy="12" r="1.8" />
    <path d="M6.7 7.6l3.6 3.6M6.7 6.4l3.5-1M6.7 16.4l3.6-3.6M6.7 17.6l3.5 1M13.8 5.8l3.7 5M13.8 12h3.4M13.8 18.2l3.7-5" />
  </Svg>
);
