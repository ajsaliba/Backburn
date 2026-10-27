// The episode picker in the top bar: which recorded run to replay.
//
// A button showing the current map and policy in words; it opens a list grouped like the data — real terrain first,
// then the direction-check maps — with one heading per map (its name and seed) and one row per policy with the burned
// area at the end of the episode. Keyboard: Enter / Space / ↓ open it, ↑ ↓ Home End move, Enter picks, Esc closes.
// (A native <select> cannot group like this or show the ids as words.)

import { useEffect, useMemo, useRef, useState } from "react";
import type { RunEntry } from "../lib/data";
import { hectares, isSynthetic, mapLabel, policyLabel } from "../lib/labels";
import { IconChevron } from "./icons";

/** Small colour per policy, the same in the button and the list. */
const POLICY_DOT: Record<string, string> = { do_nothing: "bg-white/35", random: "bg-sky-400", nearest: "bg-ember" };
const dot = (policy: string) => POLICY_DOT[policy] ?? "bg-violet-400";

interface Group {
  title: string;
  maps: { map: string; seed: number; runs: RunEntry[] }[];
}

/** Real terrain, then direction checks; inside each, maps in file order with their runs. */
function groupRuns(runs: RunEntry[]): Group[] {
  const groups: Group[] = [
    { title: "Real terrain", maps: [] },
    { title: "Direction checks", maps: [] },
  ];
  for (const r of runs) {
    const g = groups[isSynthetic(r.map) ? 1 : 0];
    let m = g.maps.find((x) => x.map === r.map && x.seed === r.seed);
    if (!m) g.maps.push((m = { map: r.map, seed: r.seed, runs: [] }));
    m.runs.push(r);
  }
  return groups.filter((g) => g.maps.length);
}

export default function EpisodePicker({ runs, value, onChange }: { runs: RunEntry[]; value: string; onChange: (id: string) => void }) {
  const [open, setOpen] = useState(false);
  const [active, setActive] = useState(value); // keyboard highlight while open
  const box = useRef<HTMLDivElement>(null);
  const list = useRef<HTMLDivElement>(null);
  const groups = useMemo(() => groupRuns(runs), [runs]);
  const order = useMemo(() => groups.flatMap((g) => g.maps.flatMap((m) => m.runs.map((r) => r.id))), [groups]);
  const current = runs.find((r) => r.id === value);

  useEffect(() => {
    if (!open) return;
    setActive(value);
    const close = (e: PointerEvent) => !box.current?.contains(e.target as Node) && setOpen(false);
    window.addEventListener("pointerdown", close);
    return () => window.removeEventListener("pointerdown", close);
  }, [open, value]);

  // Keep the highlighted row in view while moving with the keyboard.
  useEffect(() => {
    if (open) list.current?.querySelector(`[data-id="${CSS.escape(active)}"]`)?.scrollIntoView({ block: "nearest" });
  }, [open, active]);

  const pick = (id: string) => {
    onChange(id);
    setOpen(false);
  };

  const onKey = (e: React.KeyboardEvent) => {
    if (!open) {
      if (["Enter", " ", "ArrowDown"].includes(e.key)) {
        e.preventDefault();
        e.stopPropagation(); // Space must not also play / pause the replay
        setOpen(true);
      }
      return;
    }
    const i = order.indexOf(active);
    const move = (to: number) => setActive(order[Math.max(0, Math.min(order.length - 1, to))]);
    const keys: Record<string, () => void> = {
      ArrowDown: () => move(i + 1),
      ArrowUp: () => move(i - 1),
      Home: () => move(0),
      End: () => move(order.length - 1),
      Enter: () => pick(active),
      " ": () => pick(active),
      Escape: () => setOpen(false),
      Tab: () => setOpen(false),
    };
    if (keys[e.key]) {
      if (e.key !== "Tab") e.preventDefault();
      e.stopPropagation();
      keys[e.key]();
    }
  };

  return (
    <div ref={box} className="relative min-w-0" onKeyDown={onKey}>
      <button
        type="button"
        className="flex h-8 max-w-[22rem] min-w-0 items-center gap-2 rounded-lg border border-line bg-white/3 pr-2 pl-2.5 text-left text-[12.5px] text-ink outline-hidden transition-colors hover:bg-white/6 focus-visible:ring-2 focus-visible:ring-ember/60"
        aria-haspopup="listbox"
        aria-expanded={open}
        aria-label={current ? `Episode: ${mapLabel(current.map)}, ${policyLabel(current.policy)}` : "Episode"}
        onClick={() => setOpen((o) => !o)}
      >
        {current ? (
          <>
            <span className={`h-2 w-2 shrink-0 rounded-full ${dot(current.policy)}`} />
            <span className="truncate font-medium">{mapLabel(current.map)}</span>
            <span className="hidden truncate text-muted sm:inline">{policyLabel(current.policy)}</span>
          </>
        ) : (
          <span className="text-muted">Choose an episode</span>
        )}
        <IconChevron size={14} className={`ml-auto shrink-0 text-muted transition-transform ${open ? "rotate-180" : ""}`} />
      </button>

      {open && (
        <div
          ref={list}
          role="listbox"
          aria-label="Episodes"
          aria-activedescendant={`ep-${active}`}
          tabIndex={-1}
          className="glass absolute top-10 left-0 z-40 max-h-[70vh] w-[22rem] max-w-[calc(100vw-1.5rem)] overflow-y-auto p-1.5"
        >
          <div className="px-2.5 pt-1.5 text-[11px] text-faint">Recorded episodes · area burned by the end</div>
          {groups.map((g) => (
            <div key={g.title} className="pb-1">
              <div className="eyebrow px-2.5 pt-2 pb-1">{g.title}</div>
              {g.maps.map((m) => (
                <div key={`${m.map}-${m.seed}`} className="mt-1">
                  <div className="flex items-baseline justify-between px-2.5 py-1">
                    <span className="text-[12.5px] font-medium text-ink">{mapLabel(m.map)}</span>
                    <span className="text-[11px] text-faint">seed {m.seed}</span>
                  </div>
                  {m.runs.map((r) => {
                    const selected = r.id === value;
                    const highlighted = r.id === active;
                    return (
                      <div
                        key={r.id}
                        id={`ep-${r.id}`}
                        data-id={r.id}
                        role="option"
                        aria-selected={selected}
                        onClick={() => pick(r.id)}
                        onPointerMove={() => setActive(r.id)}
                        className={`flex cursor-pointer items-center gap-2.5 rounded-md py-1.5 pr-2.5 pl-4 text-[12.5px] ${highlighted ? "bg-white/8" : ""}`}
                      >
                        <span className={`h-1.5 w-1.5 shrink-0 rounded-full ${dot(r.policy)}`} />
                        <span className={selected ? "text-ink" : "text-muted"}>{policyLabel(r.policy)}</span>
                        <span className="ml-auto font-mono text-[11.5px] text-faint tabular-nums">{hectares(Number(r.metrics.burned_ha))}</span>
                        <span className={`w-3 text-center text-ember ${selected ? "" : "invisible"}`} aria-hidden="true">
                          ✓
                        </span>
                      </div>
                    );
                  })}
                </div>
              ))}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
