// Top bar: which hub this is, whether the live link is up, the fleet in three numbers, the theme switch.
import type { StreamState, Theme } from "../lib/api";
import { summary } from "../lib/fleet";
import type { Snapshot } from "../lib/types";
import { MonitorIcon, MoonIcon, SunIcon, TowerIcon } from "./icons";

const STREAM: Record<StreamState, { text: string; dot: string }> = {
  connecting: { text: "Connecting to the hub", dot: "bg-faint" },
  live: { text: "Live", dot: "bg-ok" },
  lost: { text: "Hub not answering, retrying", dot: "bg-bad" },
};

interface Props {
  snap: Snapshot | null;
  stream: StreamState;
  theme: Theme;
  onTheme: (t: Theme) => void;
}

export function TopBar({ snap, stream, theme, onTheme }: Props) {
  const s = summary(snap);
  return (
    <header className="border-b border-line bg-panel">
      <div className="flex flex-wrap items-center gap-x-6 gap-y-2 px-4 py-2.5 lg:px-6">
        <div className="flex items-center gap-2.5">
          <span className="grid size-7 place-items-center rounded-md bg-accent text-accent-ink">
            <TowerIcon width={17} height={17} />
          </span>
          <div className="leading-tight">
            <p className="text-[0.95rem] font-semibold tracking-tight">Lookout</p>
            <p className="text-xs text-muted">Training fleet</p>
          </div>
        </div>

        <div className="flex items-center gap-2 text-sm" role="status" aria-live="polite">
          <span className={`size-2 rounded-full ${STREAM[stream].dot}`} aria-hidden />
          <span className="text-muted">{STREAM[stream].text}</span>
          {snap && <span className="text-faint">on hub {snap.hub.name}</span>}
        </div>

        <dl className="flex gap-5 text-sm">
          <Count term="Online" value={`${s.online} of ${s.total}`} />
          <Count term="Training" value={String(s.running)} />
          <Count term="Paused" value={String(s.paused)} tone={s.paused ? "text-warn" : undefined} />
          <Count term="Need attention" value={String(s.attention)} tone={s.attention ? "text-bad" : undefined} />
        </dl>

        <div className="ml-auto flex items-center rounded-md border border-line p-0.5" role="radiogroup" aria-label="Colour theme">
          {([
            ["system", MonitorIcon, "Follow the system"],
            ["dark", MoonIcon, "Dark"],
            ["light", SunIcon, "Light"],
          ] as const).map(([value, Glyph, label]) => (
            <button
              key={value}
              type="button"
              role="radio"
              aria-checked={theme === value}
              title={label}
              aria-label={label}
              onClick={() => onTheme(value)}
              className={`grid size-7 place-items-center rounded ${theme === value ? "bg-raised text-text" : "text-faint hover:text-muted"}`}
            >
              <Glyph />
            </button>
          ))}
        </div>
      </div>
    </header>
  );
}

function Count({ term, value, tone }: { term: string; value: string; tone?: string }) {
  return (
    <div className="flex items-baseline gap-1.5">
      <dt className="term">{term}</dt>
      <dd className={`font-semibold ${tone ?? ""}`}>{value}</dd>
    </div>
  );
}
