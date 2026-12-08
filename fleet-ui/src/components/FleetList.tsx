// The fleet, one row per training PC, set like the viewer's Resources list: name, the state in its colour, what the
// run is doing, and a thin heat line for its progress. Arrow keys, Home and End move the selection (a listbox), so an
// admin can walk the fleet without the mouse.
import type { KeyboardEvent } from "react";
import { count, label, pct, tone, type Tone } from "../lib/fleet";
import type { Pc } from "../lib/types";

export const DOT: Record<Tone, string> = { ok: "bg-success", warn: "bg-warning", bad: "bg-danger", idle: "bg-faint" };
export const TEXT: Record<Tone, string> = { ok: "text-success", warn: "text-warning", bad: "text-danger", idle: "text-muted" };

interface Props {
  pcs: Pc[];
  selected: string | null;
  onSelect: (name: string) => void;
}

export function FleetList({ pcs, selected, onSelect }: Props) {
  function onKey(e: KeyboardEvent) {
    const i = pcs.findIndex((p) => p.name === selected);
    const target = { ArrowDown: i + 1, ArrowUp: i - 1 + pcs.length, Home: 0, End: pcs.length - 1 }[e.key];
    if (target === undefined) return;
    e.preventDefault();
    const next = pcs[target % pcs.length];
    if (next) onSelect(next.name);
  }

  return (
    <ul role="listbox" aria-label="Training PCs" tabIndex={0} onKeyDown={onKey}
      aria-activedescendant={selected ? `pc-${selected}` : undefined}
      className="grid gap-1 rounded-xl px-2 focus-visible:outline-offset-0">
      {pcs.map((pc) => {
        const t = tone(pc);
        const run = pc.status?.run;
        const active = pc.name === selected;
        const paused = pc.status?.state === "paused";
        return (
          <li key={pc.name} id={`pc-${pc.name}`} role="option" aria-selected={active} onClick={() => onSelect(pc.name)}
            className={`relative rounded-xl px-3 py-2.5 transition-colors ${active ? "bg-[var(--tint-active)]" : "hover:bg-[var(--tint-hover)]"}`}>
            {active && <span className="absolute inset-y-2.5 left-0 w-[3px] rounded-full bg-accent-ink" aria-hidden />}
            <div className="flex items-center gap-2.5">
              <span className={`size-2 shrink-0 rounded-full ${DOT[t]} ${paused ? "beat" : ""}`} aria-hidden />
              <span className="min-w-0 flex-1 truncate text-title font-medium">{pc.name}</span>
              <span className={`shrink-0 text-label font-medium ${TEXT[t]}`}>{label(pc)}</span>
            </div>
            <div className="mt-1 flex items-baseline justify-between gap-3 pl-[1.125rem] text-label text-muted">
              <span className="truncate">
                {run?.stage ? `Stage ${run.stage}` : "No run yet"}
                {run?.decisions_per_s != null && pc.status?.state === "running" ? ` · ${count(run.decisions_per_s)} decisions/s` : ""}
              </span>
              <span className="shrink-0 tabular-nums">{run?.percent != null ? `${run.percent.toFixed(1)} %` : "—"}</span>
            </div>
            <div className="mt-2 ml-[1.125rem] h-[3px] overflow-hidden rounded-full bg-line-soft">
              <div className={`h-full rounded-full ${paused ? "bg-warning/70" : "heat-fill"}`} style={{ width: `${pct(run?.percent)}%` }} />
            </div>
          </li>
        );
      })}
    </ul>
  );
}
