// Top bar, built like the viewer's (D205): the project's mark and the tool's name, the hub as a pill with the live
// dot, Help and the theme on the right, and the heat line along the bottom edge = the fleet's mean training progress.
import type { StreamState, Theme } from "../lib/api";
import { fleetProgress } from "../lib/fleet";
import type { Snapshot } from "../lib/types";
import { FlameMark, HelpIcon, MonitorIcon, MoonIcon, SunIcon } from "./icons";

const STREAM: Record<StreamState, { text: string; dot: string }> = {
  connecting: { text: "Connecting", dot: "bg-faint" },
  live: { text: "Live", dot: "bg-success text-success live-dot" },
  lost: { text: "Hub not answering, retrying", dot: "bg-danger" },
};

interface Props {
  snap: Snapshot | null;
  stream: StreamState;
  theme: Theme;
  onTheme: (t: Theme) => void;
  onHelp: () => void;
}

export function TopBar({ snap, stream, theme, onTheme, onHelp }: Props) {
  const progress = fleetProgress(snap);
  return (
    <header className="relative border-b border-line-soft bg-[linear-gradient(180deg,var(--surf-top),var(--bg))]">
      <div className="flex min-h-14 flex-wrap items-center gap-x-5 gap-y-2 px-4 py-2.5 lg:px-5">
        <div className="flex items-center gap-2.5">
          <FlameMark />
          <h1 className="text-head font-semibold tracking-[-0.02em]">Wildfire RL</h1>
          <span className="chip" data-tone="accent">Lookout</span>
          <span className="hidden text-label text-muted md:inline">Training fleet</span>
        </div>

        <div className="flex h-8 items-center gap-2 rounded-[10px] border border-line px-3 text-body" role="status" aria-live="polite">
          <span className={`size-2 rounded-full ${STREAM[stream].dot}`} aria-hidden />
          <span className="font-medium">{STREAM[stream].text}</span>
          {snap && <span className="text-muted">· hub {snap.hub.name}</span>}
        </div>

        <div className="ml-auto flex items-center gap-1.5">
          <button type="button" className="btn h-8" onClick={onHelp} aria-keyshortcuts="?">
            <HelpIcon /> Help
          </button>
          <div className="flex items-center rounded-[10px] border border-line p-0.5" role="radiogroup" aria-label="Colour theme">
            {([
              ["system", MonitorIcon, "Follow the system"],
              ["dark", MoonIcon, "Dark"],
              ["light", SunIcon, "Light"],
            ] as const).map(([value, Glyph, label]) => (
              <button key={value} type="button" role="radio" aria-checked={theme === value} title={label} aria-label={label}
                onClick={() => onTheme(value)} className="icon-btn size-7 rounded-[8px]">
                <Glyph />
              </button>
            ))}
          </div>
        </div>
      </div>

      <div className="absolute inset-x-0 -bottom-px h-0.5 bg-line-soft" role="img"
        aria-label={progress == null ? "Fleet progress unknown" : `Fleet progress ${progress.toFixed(1)} percent`}
        title={progress == null ? undefined : `Fleet progress (mean of the PCs with a plan): ${progress.toFixed(1)} %`}>
        <div className="heat-fill h-full transition-[width] duration-700" style={{ width: `${progress ?? 0}%` }} />
      </div>
    </header>
  );
}
