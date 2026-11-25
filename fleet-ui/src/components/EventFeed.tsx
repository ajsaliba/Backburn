// What happened across the fleet, newest first: connections, admin commands, warnings, crashes, finished runs.
import { feed } from "../lib/fleet";
import type { Snapshot } from "../lib/types";

const LEVEL: Record<string, string> = { WARNING: "text-warn", ERROR: "text-bad", CRITICAL: "text-bad" };

export function EventFeed({ snap }: { snap: Snapshot | null }) {
  const events = feed(snap);
  return (
    <aside aria-label="Events" className="rounded-lg border bg-panel p-4 lg:sticky lg:top-20 lg:max-h-[calc(100vh-6rem)] lg:overflow-y-auto">
      <h2 className="label mb-3">events</h2>
      {events.length === 0 && <p className="text-sm text-muted">Nothing yet.</p>}
      <ol className="grid gap-2">
        {events.map((e, i) => (
          <li key={`${e.pc}-${e.time}-${i}`} className="text-sm">
            <span className="font-mono text-xs text-muted">{new Date(e.time * 1000).toLocaleTimeString()}</span>{" "}
            <span className="font-medium">{e.pc}</span>{" "}
            <span className={LEVEL[e.level] ?? ""}>{e.message}</span>
          </li>
        ))}
      </ol>
    </aside>
  );
}
