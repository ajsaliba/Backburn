// A short memory of each PC's numbers for the sparklines (kept in the browser only; pure, tested in fleet.test.ts).
// One sample per heartbeat (5 s); 120 samples = the last 10 minutes.
import type { Snapshot } from "./types";

export interface Sample {
  t: number; // the PC's own status time (unix s)
  speed: number | null; // decisions per second
  gpu: number | null; // GPU utilisation %
  cpu: number | null; // CPU %
}

export type History = Record<string, Sample[]>;

export const HISTORY_LENGTH = 120;

/** History plus the samples of a new snapshot. Only a NEW heartbeat (a later status time) adds a sample, because the
 * hub also pushes snapshots for events and replies. Returns the same object when nothing was added. */
export function addSnapshot(history: History, snap: Snapshot, limit = HISTORY_LENGTH): History {
  let changed = false;
  const next: History = { ...history };
  for (const pc of snap.pcs) {
    const st = pc.status;
    if (!st) continue;
    const list = next[pc.name] ?? [];
    if (list.length && list[list.length - 1].t >= st.time) continue;
    const sample: Sample = {
      t: st.time,
      speed: st.state === "paused" ? 0 : (st.run.decisions_per_s ?? null),
      gpu: st.machine.gpus[0]?.util_pct ?? null,
      cpu: st.machine.cpu_pct,
    };
    next[pc.name] = [...list, sample].slice(-limit);
    changed = true;
  }
  return changed ? next : history;
}

/** SVG polyline points for values in a width × height box (missing values skipped; flat line if constant). */
export function sparkPoints(values: (number | null)[], width: number, height: number, max?: number): string {
  const known = values.map((v, i) => [i, v] as const).filter((p): p is readonly [number, number] => p[1] != null);
  if (known.length < 2) return "";
  const top = max ?? Math.max(...known.map(([, v]) => v), 1e-9) * 1.15; // headroom: a steady value is a calm line
  const step = width / Math.max(values.length - 1, 1);
  return known
    .map(([i, v]) => `${(i * step).toFixed(1)},${(height - (Math.min(v, top) / top) * height).toFixed(1)}`)
    .join(" ");
}
