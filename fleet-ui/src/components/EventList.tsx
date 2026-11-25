// A list of events, newest first: connections, admin commands, warnings, crashes, finished runs.
import type { FleetEvent } from "../lib/types";

const LEVEL: Record<string, string> = { WARNING: "bg-warn", ERROR: "bg-bad", CRITICAL: "bg-bad" };

export function EventList({ events, empty, showPc = false }: { events: (FleetEvent & { pc?: string })[]; empty: string; showPc?: boolean }) {
  if (events.length === 0) return <p className="text-sm text-muted">{empty}</p>;
  return (
    <ol className="grid gap-3">
      {events.map((e, i) => (
        <li key={`${e.time}-${i}`} className="flex gap-3 text-sm">
          <span className={`mt-1.5 size-1.5 shrink-0 rounded-full ${LEVEL[e.level] ?? "bg-faint"}`} aria-hidden />
          <div className="min-w-0">
            <p className="text-xs text-faint">
              <time dateTime={new Date(e.time * 1000).toISOString()}>{new Date(e.time * 1000).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit" })}</time>
              {showPc && e.pc && <span className="font-medium text-muted">{"  "}{e.pc}</span>}
            </p>
            <p className="break-words">{e.message}</p>
          </div>
        </li>
      ))}
    </ol>
  );
}
