import type { SiteContent } from "../../../shared/content";
import { Card, CardTitle, Section } from "../components/ui";

export function Evaluation({ evaluation }: { evaluation: SiteContent["evaluation"] }) {
  return (
    <Section
      id="evaluation"
      eyebrow="Evaluation"
      title="Judged on fires it has never seen"
      intro="The learned commander has to beat strong dispatch rules on held-out terrain, ignitions and winds, over several seeds."
    >
      <div className="grid gap-4 md:grid-cols-3">
        <Card rows={2}>
          <CardTitle>Six baselines, weakest to strongest</CardTitle>
          <ol className="mt-4 space-y-2.5 text-muted">
            {evaluation.baselines.map((b, i) => (
              <li key={b} className="flex gap-3">
                <span className="w-4 shrink-0 font-serif text-accent-ink">{i + 1}</span>
                {b}
              </li>
            ))}
          </ol>
        </Card>
        <Card rows={2}>
          <CardTitle>Metrics</CardTitle>
          <ul className="mt-4 space-y-2.5 text-muted">
            {evaluation.metrics.map((m) => (
              <li key={m}>{m}</li>
            ))}
          </ul>
        </Card>
        <Card rows={2}>
          <CardTitle>Protocol</CardTitle>
          <ul className="mt-4 space-y-2.5 leading-relaxed text-muted">
            {evaluation.protocol.map((p) => (
              <li key={p}>{p}</li>
            ))}
          </ul>
        </Card>
      </div>

      <div className="mt-6 overflow-hidden rounded-2xl border border-line-soft bg-surface">
        {/* The visible title sits outside the scrolling area so it never gets cut off on a phone;
            the <caption> repeats it for screen readers. */}
        <div className="px-6 pt-6 pb-3 sm:px-7" aria-hidden="true">
          <p className="font-serif text-xl">Current results</p>
          <p className="mt-1 text-sm text-muted">{evaluation.resultsCaption}</p>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full min-w-[36rem] text-left">
            <caption className="sr-only">Current results. {evaluation.resultsCaption}</caption>
            <thead>
              <tr className="border-b border-line-soft text-sm text-faint">
                {evaluation.resultsHeader.map((h) => (
                  <th key={h} scope="col" className="px-6 py-3 font-medium sm:px-7">
                    {h}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {evaluation.results.map((r) => (
                <tr key={r.cells[0]} className="border-b border-line-soft last:border-0">
                  {r.cells.map((c, i) =>
                    i === 0 ? (
                      <th key={i} scope="row" className="px-6 py-4 font-medium sm:px-7">
                        {c}
                      </th>
                    ) : (
                      <td key={i} className="px-6 py-4 font-mono text-[13px] whitespace-nowrap text-muted sm:px-7">
                        {c}
                      </td>
                    ),
                  )}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      <div className="mt-6 flex gap-4 rounded-2xl bg-panel p-6 sm:p-7">
        <span className="w-1 shrink-0 rounded-full bg-accent" aria-hidden="true" />
        <div>
          <p className="font-serif text-xl">Where RL stands</p>
          <p className="mt-2 leading-relaxed text-muted">{evaluation.honesty}</p>
        </div>
      </div>
    </Section>
  );
}
