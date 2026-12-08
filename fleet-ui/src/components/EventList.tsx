// A list of events, newest first: connections, admin commands, warnings, crashes, finished runs. The time and the PC
// are set as telemetry; warnings and errors get their colour on the dot and a chip.
import type { FleetEvent } from "../lib/types";

const DOT: Record<string, string> = { WARNING: "bg-warning", ERROR: "bg-danger", CRITICAL: "bg-danger" };
const CHIP: Record<string, string> = { WARNING: "warn", ERROR: "bad", CRITICAL: "bad" };

export function EventList({ events, empty, showPc = false }: { events: (FleetEvent & { pc?: string })[]; empty: string; showPc?: boolean }) {
  if (events.length === 0) return <p className="text-body text-muted">{empty}</p>;
  return (
    <ol className="relative grid gap-3.5 before:absolute before:inset-y-1 before:left-[3px] before:w-px before:bg-line-soft">
      {events.map((e, i) => (
        <li key={`${e.time}-${i}`} className="relative flex gap-3">
          <span className={`relative mt-1.5 size-[7px] shrink-0 rounded-full ring-2 ring-[var(--surf-bot)] ${DOT[e.level] ?? "bg-faint"}`} aria-hidden />
          <div className="min-w-0">
            <p className="flex flex-wrap items-center gap-x-2 gap-y-0.5">
              <time className="telemetry tabular-nums" dateTime={new Date(e.time * 1000).toISOString()}>
                {new Date(e.time * 1000).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit" })}
              </time>
              {showPc && e.pc && <span className="telemetry text-accent-ink">{e.pc}</span>}
              {CHIP[e.level] && <span className="chip" data-tone={CHIP[e.level]}>{e.level.toLowerCase()}</span>}
            </p>
            <p className="mt-0.5 text-body break-words">{e.message}</p>
          </div>
        </li>
      ))}
    </ol>
  );
}
