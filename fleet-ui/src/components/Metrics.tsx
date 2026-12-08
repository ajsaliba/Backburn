// Building blocks of the detail view: the status card (the viewer's KPI cards: a telemetry label, a big number with
// its unit, a chip and a sparkline), the curriculum stage bar, and a machine load meter.
import type { ReactNode } from "react";
import { count, pct } from "../lib/fleet";
import { sparkPoints } from "../lib/history";
import type { StageProgress } from "../lib/types";

interface StatProps {
  term: string;
  value: string;
  unit?: string;
  chip?: ReactNode;
  note?: ReactNode;
  series?: (number | null)[];
  max?: number;
  stroke?: string; // the sparkline's colour class
}

/** A status card: what it is (small capitals), the number that matters, a note, and a 10-minute sparkline. */
export function Stat({ term, value, unit, chip, note, series, max, stroke = "text-accent-ink" }: StatProps) {
  const points = series ? sparkPoints(series, 120, 28, max) : "";
  return (
    <div className="card flex min-w-0 flex-col px-4 py-3.5">
      <div className="flex items-center gap-2">
        <p className="telemetry truncate">{term}</p>
        {chip}
      </div>
      <p className="mt-2 truncate text-kpi font-medium tracking-[-0.02em]">
        {value}
        {unit && <span className="ml-1 text-body font-normal text-muted">{unit}</span>}
      </p>
      {note && <p className="mt-1.5 truncate text-label text-muted">{note}</p>}
      {series && (
        <svg viewBox="0 0 120 28" preserveAspectRatio="none" className="mt-auto h-7 w-full pt-2" aria-hidden>
          {points ? (
            <polyline points={points} fill="none" stroke="currentColor" strokeWidth="1.5" vectorEffect="non-scaling-stroke" className={stroke} />
          ) : (
            <line x1="0" y1="27" x2="120" y2="27" stroke="currentColor" strokeDasharray="2 3" className="text-faint" />
          )}
        </svg>
      )}
    </div>
  );
}

/** The curriculum as one bar: each stage's width is its share of the plan, filled by what is done of it. */
export function StageBar({ stages, current }: { stages: StageProgress[]; current?: string }) {
  const total = stages.reduce((s, x) => s + x.planned, 0) || 1;
  return (
    <div>
      <div className="flex h-2.5 gap-1" role="img"
        aria-label={stages.map((s) => `${s.name} ${Math.round((100 * s.done) / s.planned)}%`).join(", ")}>
        {stages.map((s) => (
          <div key={s.name} className="relative overflow-hidden rounded-full bg-line-soft" style={{ width: `${(100 * s.planned) / total}%` }}>
            <div className={`absolute inset-y-0 left-0 rounded-full ${s.finished ? "bg-accent-ink/55" : "heat-fill"}`}
              style={{ width: `${pct((100 * s.done) / s.planned)}%` }} />
          </div>
        ))}
      </div>
      <ul className="mt-3 flex flex-wrap gap-x-6 gap-y-2">
        {stages.map((s) => (
          <li key={s.name} className="min-w-0">
            <p className={`telemetry ${s.name === current ? "text-accent-ink" : ""}`}>
              {s.name}{s.finished ? " ✓" : s.name === current ? " · now" : ""}
            </p>
            <p className="text-label text-muted">{count(s.done)} of {count(s.planned)}</p>
          </li>
        ))}
      </ul>
    </div>
  );
}

/** A load meter: label, value text, bar (blue = load; red when hot). */
export function Meter({ term, value, text, hot = false }: { term: string; value: number | null; text: string; hot?: boolean }) {
  return (
    <div>
      <div className="flex items-baseline justify-between gap-3">
        <span className="telemetry truncate">{term}</span>
        <span className={`shrink-0 text-label tabular-nums ${hot ? "text-danger" : "text-muted"}`}>{text}</span>
      </div>
      <div className="mt-1.5 h-1.5 overflow-hidden rounded-full bg-line-soft" role="progressbar" aria-label={term}
        aria-valuenow={Math.round(pct(value))} aria-valuemin={0} aria-valuemax={100}>
        <div className={`h-full rounded-full transition-[width] duration-700 ${hot ? "bg-danger" : "bg-info"}`}
          style={{ width: `${pct(value)}%` }} />
      </div>
    </div>
  );
}

/** A titled surface: the panels of the detail view (budget, curriculum, machine). */
export function Panel({ id, title, aside, children }: { id: string; title: string; aside?: ReactNode; children: ReactNode }) {
  return (
    <section aria-labelledby={id} className="surface p-5">
      <div className="mb-4 flex flex-wrap items-baseline justify-between gap-2">
        <h3 id={id} className="section-title">{title}</h3>
        {aside && <div className="text-body text-muted">{aside}</div>}
      </div>
      {children}
    </section>
  );
}
