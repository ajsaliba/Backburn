// The 72-hour budget of one run (D229): used time as the heat line, paused time beside it in amber hatching ("not
// counted"), what is left, and whether the budget reaches the end of the plan. It makes the pause visible.
import { type BudgetView } from "../lib/budget";
import { hours } from "../lib/fleet";
import { Panel } from "./Metrics";

export function BudgetStrip({ view }: { view: BudgetView }) {
  const pausedPct = Math.min(100 - view.usedPct, (100 * view.pausedH) / view.budgetH);
  const short = view.coverPct != null && view.coverPct < 99.5;
  return (
    <Panel id="budget-title" title={`${view.budgetH}-hour training budget`}
      aside={view.clockStopped
        ? <span className="chip" data-tone="warn">Clock stopped while paused</span>
        : <span><span className="font-medium text-fg">{hours(view.leftH)}</span> left</span>}>
      <div className="relative h-8 overflow-hidden rounded-[10px] bg-line-soft" role="img"
        aria-label={`${hours(view.activeH)} used, ${hours(view.pausedH)} paused and not counted, ${hours(view.leftH)} left of ${view.budgetH} hours`}>
        <div className="heat-fill absolute inset-y-0 left-0" style={{ width: `${view.usedPct}%` }} />
        {pausedPct > 0.2 && (
          <div className="hatch absolute inset-y-0 border-l-2 border-warning" title="Paused: not counted"
            style={{ left: `${view.usedPct}%`, width: `${Math.max(pausedPct, 0.8)}%` }} />
        )}
        {[0.25, 0.5, 0.75].map((f) => (
          <div key={f} className="absolute inset-y-0 w-px bg-[var(--bg)]/60" style={{ left: `${f * 100}%` }} aria-hidden />
        ))}
        {view.clockStopped && (
          <div className="beat absolute inset-y-0 w-0.5 bg-warning" style={{ left: `${Math.min(view.usedPct, 99.5)}%` }} aria-hidden />
        )}
      </div>
      <div className="mt-1.5 flex justify-between text-micro text-faint" aria-hidden>
        <span>0 h</span><span>{view.budgetH / 4} h</span><span>{view.budgetH / 2} h</span><span>{(3 * view.budgetH) / 4} h</span><span>{view.budgetH} h</span>
      </div>

      <dl className="mt-4 grid grid-cols-2 gap-x-6 gap-y-3 sm:grid-cols-4">
        <Item term="Used" value={hours(view.activeH)} swatch="heat-fill" />
        <Item term="Paused, not counted" value={hours(view.pausedH)} swatch="hatch border border-warning" />
        <Item term="Left" value={hours(view.leftH)} swatch="bg-line border border-line" />
        <Item term="Rest of the plan needs" value={view.runLeftH == null ? "—" : hours(view.runLeftH)} tone={short ? "text-warning" : undefined} />
      </dl>
      {short && (
        <p className="mt-4 rounded-xl border border-warning/40 bg-warning/10 px-3.5 py-2.5 text-body">
          At the current speed the budget ends before the plan: about <strong>{view.coverPct!.toFixed(0)} %</strong> of the
          planned decisions will be learned. COMMANDER saves the model when the budget ends.
        </p>
      )}
    </Panel>
  );
}

function Item({ term, value, swatch, tone }: { term: string; value: string; swatch?: string; tone?: string }) {
  return (
    <div>
      <dt className="telemetry flex items-center gap-1.5">
        {swatch && <span className={`inline-block size-2.5 rounded-[3px] ${swatch}`} aria-hidden />}
        {term}
      </dt>
      <dd className={`mt-1 text-figure font-medium tracking-[-0.01em] ${tone ?? ""}`}>{value}</dd>
    </div>
  );
}
