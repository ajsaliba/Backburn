// Inline stroke icons (24-unit grid, 1.75 stroke): no icon package to install, and they inherit the text colour.
import type { SVGProps } from "react";

type P = SVGProps<SVGSVGElement>;

function Icon({ children, ...props }: P) {
  return (
    <svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" strokeWidth={1.75}
      strokeLinecap="round" strokeLinejoin="round" aria-hidden {...props}>
      {children}
    </svg>
  );
}

export const PauseIcon = (p: P) => (
  <Icon {...p}><rect x="6" y="5" width="4" height="14" rx="1" /><rect x="14" y="5" width="4" height="14" rx="1" /></Icon>
);
export const PlayIcon = (p: P) => <Icon {...p}><path d="M7 5v14l11-7z" /></Icon>;
export const StopIcon = (p: P) => <Icon {...p}><rect x="6" y="6" width="12" height="12" rx="1.5" /></Icon>;
export const PingIcon = (p: P) => (
  <Icon {...p}><path d="M5 12a7 7 0 0 1 14 0" /><path d="M8.5 12a3.5 3.5 0 0 1 7 0" /><circle cx="12" cy="12" r="1" /></Icon>
);
export const TerminalIcon = (p: P) => (
  <Icon {...p}><rect x="3" y="4" width="18" height="16" rx="2" /><path d="m7 9 3 3-3 3M13 15h4" /></Icon>
);
export const SunIcon = (p: P) => (
  <Icon {...p}><circle cx="12" cy="12" r="4" /><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4" /></Icon>
);
export const MoonIcon = (p: P) => <Icon {...p}><path d="M20 14.5A8 8 0 0 1 9.5 4 8 8 0 1 0 20 14.5z" /></Icon>;
export const MonitorIcon = (p: P) => (
  <Icon {...p}><rect x="3" y="4" width="18" height="12" rx="2" /><path d="M8 20h8M12 16v4" /></Icon>
);
export const AlertIcon = (p: P) => (
  <Icon {...p}><path d="M12 3 2 20h20L12 3z" /><path d="M12 10v4M12 17v.5" /></Icon>
);
export const TowerIcon = (p: P) => (
  <Icon {...p}><path d="M9 21 11 9h2l2 12M7 9h10M8 9l4-6 4 6M9.5 15h5" /></Icon>
);
export const CopyIcon = (p: P) => (
  <Icon {...p}><rect x="8" y="8" width="12" height="12" rx="2" /><path d="M16 8V6a2 2 0 0 0-2-2H6a2 2 0 0 0-2 2v8a2 2 0 0 0 2 2h2" /></Icon>
);
export const HelpIcon = (p: P) => (
  <Icon {...p}><circle cx="12" cy="12" r="9" /><path d="M9.5 9.5a2.5 2.5 0 1 1 3.5 2.3c-.6.3-1 .9-1 1.6v.6M12 17v.5" /></Icon>
);
export const CloseIcon = (p: P) => <Icon {...p}><path d="M6 6l12 12M18 6 6 18" /></Icon>;
export const PcIcon = (p: P) => (
  <Icon {...p}><rect x="3" y="4" width="18" height="12" rx="2" /><path d="M7 20h10M9 16l-.5 4M15 16l.5 4M7 8h4" /></Icon>
);
/** One flame of the project mark; FlameMark narrows, leans and mirrors it. */
const FLAME =
  "M16 4.5C17.6 8.6 22.5 11.4 22.5 16.6a6.5 6.5 0 0 1-13 0c0-2.8 1.3-4.6 2.8-6.1.2 2 1.1 3.2 2.3 3.6-.4-3.4.2-6.4 1.4-9.6z";
/**
 * The project's mark, the Backburn two flames meeting over a containment line (D255, same shapes as the viewer's and
 * the website's), filled ember → Nomex, the heat line's colours.
 */
export const FlameMark = (p: P) => (
  <svg viewBox="4 3.5 24 24" width="22" height="22" aria-hidden {...p}>
    <defs>
      <linearGradient id="lookout-flame" x1="0" y1="1" x2="0" y2="0">
        <stop offset="0" stopColor="#ff5f1f" />
        <stop offset="1" stopColor="#f5c400" />
      </linearGradient>
    </defs>
    <g fill="url(#lookout-flame)">
      <path transform="translate(9.2 23.4) skewX(-22.2) scale(.615 .9) translate(-16 -23.1)" d={FLAME} />
      <path transform="translate(22.8 23.4) skewX(22.2) scale(-.615 .9) translate(-16 -23.1)" d={FLAME} />
    </g>
    <path d="M7 26.5h18" stroke="#ff5f1f" strokeWidth={1.8} strokeLinecap="round" />
  </svg>
);
