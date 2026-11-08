import type { SiteContent } from "../../../shared/content";
import { CardTitle, Cell, Panels, Section } from "../components/ui";

/** Shows the mean bright and its confidence interval dim. Content strings look like "177 [122, 236]"; "0 %" has no interval. */
function Measure({ text }: { text: string }) {
  const [mean, interval] = text.split(" [");
  return (
    <>
      <span className="text-lg font-medium text-fg">{mean}</span>
      {interval && <span className="ml-2 font-mono text-[13px] text-muted">[{interval}</span>}
    </>
  );
}

export function Evaluation({ evaluation }: { evaluation: SiteContent["evaluation"] }) {
  return (
    <Section
      id="evaluation"
      title="Judged on fires it has never seen"
      intro="The learned commander has to beat strong dispatch rules on held-out terrain, ignitions and winds, over several seeds."
    >
      <Panels className="md:grid-cols-3">
        <Cell rows={2}>
          <CardTitle>Six baselines, weakest to strongest</CardTitle>
          <ol className="mt-4 space-y-2.5 text-[17px] text-muted">
            {evaluation.baselines.map((b, i) => (
              <li key={b} className="flex gap-3">
                <span className="w-4 shrink-0 pt-1 font-mono text-[13px] font-semibold text-accent-ink">{i + 1}</span>
                {b}
              </li>
            ))}
          </ol>
        </Cell>
        <Cell rows={2}>
          <CardTitle>Metrics</CardTitle>
          <ul className="mt-4 space-y-2.5 text-[17px] text-muted">
            {evaluation.metrics.map((m) => (
              <li key={m}>{m}</li>
            ))}
          </ul>
        </Cell>
        <Cell rows={2}>
          <CardTitle>Protocol</CardTitle>
          <ul className="mt-4 space-y-2.5 text-[17px] leading-relaxed text-muted">
            {evaluation.protocol.map((p) => (
              <li key={p}>{p}</li>
            ))}
          </ul>
        </Cell>
      </Panels>

      <div data-reveal className="mt-24 xl:mt-32">
        {/* The visible title sits outside the scrolling area so it never gets cut off on a phone;
            the <caption> repeats it for screen readers. */}
        <div className="text-center" aria-hidden="true">
          <p className="text-[2rem] leading-tight font-medium tracking-[-0.03em] sm:text-[2.5rem]">Current results</p>
          <p className="mt-3 text-[17px] text-muted">{evaluation.resultsCaption}</p>
        </div>
        {/* tabIndex: keyboard users can focus this area and scroll it sideways on a narrow screen. */}
        <div className="mt-10 overflow-x-auto" tabIndex={0} role="region" aria-label="Current results table">
          <table className="w-full min-w-[42rem] text-left">
            <caption className="sr-only">Current results. {evaluation.resultsCaption}</caption>
            <thead>
              <tr className="border-b border-line">
                {evaluation.resultsHeader.map((h) => (
                  <th key={h} scope="col" className="py-3 pr-6 text-[15px] font-medium text-muted">
                    {h}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {evaluation.results.map((r) => (
                <tr key={r.cells[0]} className="border-b border-line-soft">
                  {r.cells.map((c, i) =>
                    i === 0 ? (
                      <th key={i} scope="row" className="py-5 pr-6 text-lg font-medium">
                        {c}
                      </th>
                    ) : (
                      <td key={i} className="py-5 pr-6 whitespace-nowrap">
                        <Measure text={c} />
                      </td>
                    ),
                  )}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      <div data-reveal className="mt-10 bg-warning/10 p-6 sm:p-8">
        <p className="flex items-center gap-2.5 text-[15px] font-medium text-warning">
          <span className="size-2 rounded-full bg-warning" aria-hidden="true" />
          Where RL stands
        </p>
        <p className="mt-2 max-w-3xl text-lg leading-relaxed text-fg">{evaluation.honesty}</p>
      </div>
    </Section>
  );
}
