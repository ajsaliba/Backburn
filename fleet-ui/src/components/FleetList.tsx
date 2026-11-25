// The fleet, one row per training PC: the state dot, name, what it is doing, how far, how fast.
// Arrow keys move the selection (a listbox), so an admin can walk the fleet without the mouse.
import { type KeyboardEvent, useRef } from "react";
import { count, label, pct, tone, type Tone } from "../lib/fleet";
import type { Pc } from "../lib/types";

export const DOT: Record<Tone, string> = { ok: "bg-ok", warn: "bg-warn", bad: "bg-bad", idle: "bg-faint" };
export const TEXT: Record<Tone, string> = { ok: "text-ok", warn: "text-warn", bad: "text-bad", idle: "text-muted" };

interface Props {
  pcs: Pc[];
  selected: string | null;
  onSelect: (name: string) => void;
}

export function FleetList({ pcs, selected, onSelect }: Props) {
  const list = useRef<HTMLUListElement>(null);

  function onKey(e: KeyboardEvent) {
    if (e.key !== "ArrowDown" && e.key !== "ArrowUp") return;
    e.preventDefault();
    const i = pcs.findIndex((p) => p.name === selected);
    const next = pcs[(i + (e.key === "ArrowDown" ? 1 : pcs.length - 1)) % pcs.length];
    if (next) onSelect(next.name);
  }

  return (
    <ul ref={list} role="listbox" aria-label="Training PCs" tabIndex={0} onKeyDown={onKey}
      aria-activedescendant={selected ? `pc-${selected}` : undefined}
      className="divide-y divide-line-soft focus-visible:outline-offset-[-2px]">
      {pcs.map((pc) => {
        const t = tone(pc);
        const run = pc.status?.run;
        const active = pc.name === selected;
        return (
          <li key={pc.name} id={`pc-${pc.name}`} role="option" aria-selected={active}
            onClick={() => onSelect(pc.name)}
            className={`relative cursor-pointer px-4 py-3 transition-colors ${active ? "bg-raised" : "hover:bg-raised/50"}`}>
            {active && <span className="absolute inset-y-0 left-0 w-0.5 bg-accent" aria-hidden />}
            <div className="flex items-center gap-2.5">
              <span className={`size-2 shrink-0 rounded-full ${DOT[t]} ${pc.status?.state === "paused" ? "beat" : ""}`} aria-hidden />
              <span className="min-w-0 flex-1 truncate font-medium">{pc.name}</span>
              <span className={`shrink-0 text-xs ${TEXT[t]}`}>{label(pc)}</span>
            </div>
            <div className="mt-2 flex items-center gap-3 pl-[1.125rem]">
              <div className="h-1 flex-1 overflow-hidden rounded-full bg-sunken">
                <div className={`h-full rounded-full ${pc.status?.state === "paused" ? "bg-warn/60" : "bg-accent"}`}
                  style={{ width: `${pct(run?.percent)}%` }} />
              </div>
              <span className="w-12 shrink-0 text-right text-xs tabular-nums text-muted">
                {run?.percent != null ? `${run.percent.toFixed(1)}%` : "—"}
              </span>
            </div>
            <p className="mt-1 truncate pl-[1.125rem] text-xs text-faint">
              {run?.stage ? `Stage ${run.stage}` : "No run yet"}
              {run?.decisions_per_s != null && pc.status?.state === "running" ? `, ${count(run.decisions_per_s)} decisions/s` : ""}
            </p>
          </li>
        );
      })}
    </ul>
  );
}
