// The 72-hour budget of one run (D229): used time, paused time drawn beside it as "not counted", what is left, and
// whether the budget reaches the end of the plan. LOOKOUT's one memorable element: it makes the pause visible.
import { type BudgetView } from "../lib/budget";
import { hours } from "../lib/fleet";

export function BudgetStrip({ view }: { view: BudgetView }) {
  const pausedPct = Math.min(100 - view.usedPct, (100 * view.pausedH) / view.budgetH);
  return (
    <section aria-labelledby="budget-title" className="rounded-lg border border-line bg-panel p-4">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h3 id="budget-title" className="text-sm font-semibold">{view.budgetH}-hour training budget</h3>
        <p className={`text-sm ${view.clockStopped ? "text-warn" : "text-muted"}`}>
          {view.clockStopped ? "Clock stopped while paused" : `${hours(view.leftH)} left`}
        </p>
      </div>

      <div className="relative mt-3 h-7 overflow-hidden rounded-md bg-sunken" role="img"
        aria-label={`${hours(view.activeH)} used, ${hours(view.pausedH)} paused and not counted, ${hours(view.leftH)} left of ${view.budgetH} hours`}>
        <div className="absolute inset-y-0 left-0 bg-accent/85" style={{ width: `${view.usedPct}%` }} />
        {pausedPct > 0.2 && (
          <div className="hatch absolute inset-y-0 border-l border-accent" title="Paused: not counted"
            style={{ left: `${view.usedPct}%`, width: `${Math.max(pausedPct, 0.8)}%` }} />
        )}
        {[0.25, 0.5, 0.75].map((f) => (
          <div key={f} className="absolute inset-y-0 w-px bg-line" style={{ left: `${f * 100}%` }} aria-hidden />
        ))}
        {view.clockStopped && (
          <div className="beat absolute inset-y-0 w-0.5 bg-warn" style={{ left: `${Math.min(view.usedPct, 99.5)}%` }} aria-hidden />
        )}
      </div>
      <div className="mt-1 flex justify-between text-[0.7rem] text-faint" aria-hidden>
        <span>0 h</span><span>{view.budgetH / 4} h</span><span>{view.budgetH / 2} h</span><span>{(3 * view.budgetH) / 4} h</span><span>{view.budgetH} h</span>
      </div>

      <dl className="mt-3 grid grid-cols-2 gap-x-6 gap-y-2 text-sm sm:grid-cols-4">
        <Item term="Used" value={hours(view.activeH)} swatch="bg-accent/85" />
        <Item term="Paused, not counted" value={hours(view.pausedH)} swatch="hatch border border-accent" />
        <Item term="Left" value={hours(view.leftH)} swatch="bg-sunken border border-line" />
        <Item term="Plan needs" value={view.runLeftH == null ? "—" : hours(view.runLeftH)} />
      </dl>
      {view.coverPct != null && view.coverPct < 99.5 && (
        <p className="mt-3 rounded-md border border-warn/40 bg-warn/10 px-3 py-2 text-sm">
          At the current speed the budget ends before the plan: about {view.coverPct.toFixed(0)}% of the planned
          decisions will be learned. COMMANDER saves the model when the budget ends.
        </p>
      )}
    </section>
  );
}

function Item({ term, value, swatch }: { term: string; value: string; swatch?: string }) {
  return (
    <div>
      <dt className="term flex items-center gap-1.5">
        {swatch && <span className={`inline-block size-2.5 rounded-sm ${swatch}`} aria-hidden />}
        {term}
      </dt>
      <dd className="font-medium">{value}</dd>
    </div>
  );
}
