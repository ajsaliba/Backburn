// Small building blocks of the detail view: the curriculum stage bar, a metric with its sparkline, a load meter.
import { count, pct } from "../lib/fleet";
import { sparkPoints } from "../lib/history";
import type { StageProgress } from "../lib/types";

/** The curriculum as one bar: each stage's width is its share of the plan, filled by what is done of it. */
export function StageBar({ stages, current }: { stages: StageProgress[]; current?: string }) {
  const total = stages.reduce((s, x) => s + x.planned, 0) || 1;
  return (
    <div>
      <div className="flex h-2.5 gap-0.5 overflow-hidden rounded-full" role="img"
        aria-label={stages.map((s) => `${s.name} ${Math.round((100 * s.done) / s.planned)}%`).join(", ")}>
        {stages.map((s) => (
          <div key={s.name} className="relative bg-sunken" style={{ width: `${(100 * s.planned) / total}%` }}>
            <div className={`absolute inset-y-0 left-0 ${s.finished ? "bg-accent/60" : "bg-accent"}`}
              style={{ width: `${pct((100 * s.done) / s.planned)}%` }} />
          </div>
        ))}
      </div>
      <div className="mt-1.5 flex gap-0.5">
        {stages.map((s) => (
          <div key={s.name} className="min-w-0 text-xs" style={{ width: `${(100 * s.planned) / total}%` }}>
            <p className={`truncate ${s.name === current ? "font-semibold text-text" : "text-muted"}`}>{s.name}</p>
            <p className="truncate text-faint">{count(s.done)} of {count(s.planned)}</p>
          </div>
        ))}
      </div>
    </div>
  );
}

interface MetricProps {
  term: string;
  value: string;
  note?: string;
  noteTone?: string;
  series?: (number | null)[];
  max?: number;
}

/** A number with its label and, when there is history, a 10-minute sparkline under it. */
export function Metric({ term, value, note, noteTone, series, max }: MetricProps) {
  const points = series ? sparkPoints(series, 120, 28, max) : "";
  return (
    <div className="min-w-0 rounded-lg border border-line bg-panel p-3">
      <p className="term">{term}</p>
      <p className="mt-0.5 truncate text-lg font-semibold tracking-tight">{value}</p>
      {note && <p className={`truncate text-xs ${noteTone ?? "text-faint"}`}>{note}</p>}
      {series && (
        <svg viewBox="0 0 120 28" preserveAspectRatio="none" className="mt-2 h-7 w-full" aria-hidden>
          {points ? (
            <polyline points={points} fill="none" stroke="currentColor" strokeWidth="1.5" vectorEffect="non-scaling-stroke"
              className="text-accent" />
          ) : (
            <line x1="0" y1="27" x2="120" y2="27" stroke="currentColor" strokeDasharray="2 3" className="text-line" />
          )}
        </svg>
      )}
    </div>
  );
}

/** A load meter: label, value text, bar (ember when hot). */
export function Meter({ term, value, text, hot = false }: { term: string; value: number | null; text: string; hot?: boolean }) {
  return (
    <div>
      <div className="flex items-baseline justify-between gap-3">
        <span className="term truncate">{term}</span>
        <span className={`shrink-0 text-xs tabular-nums ${hot ? "text-bad" : "text-muted"}`}>{text}</span>
      </div>
      <div className="mt-1.5 h-1.5 overflow-hidden rounded-full bg-sunken" role="progressbar" aria-label={term}
        aria-valuenow={Math.round(pct(value))} aria-valuemin={0} aria-valuemax={100}>
        <div className={`h-full rounded-full transition-[width] duration-700 ${hot ? "bg-bad" : "bg-water"}`}
          style={{ width: `${pct(value)}%` }} />
      </div>
    </div>
  );
}
