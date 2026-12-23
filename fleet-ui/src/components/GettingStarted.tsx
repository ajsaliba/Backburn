// The "no training PC yet" guide: shown only before the first PC connects to the hub, so App loads it on demand
// (PageSpeed Insights "unused JavaScript", D262).
import type { ReactNode } from "react";
import { CopyIcon, PcIcon } from "./icons";

export function GettingStarted({ addresses, port }: { addresses: string[]; port: number }) {
  const ip = addresses[0] ?? "<this PC's IP address>";
  const command = `sentry.cmd -Hub ${ip} -Seed 0`;
  return (
    <div className="surface mx-auto max-w-2xl p-8">
      <span className="grid size-10 place-items-center rounded-xl bg-[var(--tint-active)] text-accent-ink"><PcIcon width={20} height={20} /></span>
      <p className="telemetry mt-4">Getting started</p>
      <h2 className="mt-1 text-figure font-semibold">No training PC has connected yet</h2>
      <p className="mt-2 text-body text-muted">Three steps connect a training PC to this hub.</p>
      <ol className="mt-6 grid gap-5">
        <Step n={1} title="Give the PC the fleet token">
          Copy the <code className="text-fg">.fleet-token</code> file from this PC's repository folder into the training PC's
          package folder. Without the same token the hub refuses the PC.
        </Step>
        <Step n={2} title={`Let port ${port} in`}>
          <code className="text-fg">deploy\fleet\watchtower.cmd</code> asks Windows once for this. The PC must reach one of
          these addresses: {addresses.length ? addresses.join(", ") : "no network address was found"}.
        </Step>
        <Step n={3} title="Start the training through SENTRY">
          In the training PC's package folder:
          <span className="mt-2 flex items-center gap-2 rounded-[10px] border border-line bg-[var(--bg)]/60 px-3 py-2 font-[ui-monospace,Consolas,monospace] text-body text-fg">
            <span className="flex-1 truncate">{command}</span>
            <button type="button" className="icon-btn size-7" title="Copy the command" aria-label="Copy the command"
              onClick={() => void navigator.clipboard?.writeText(command)}>
              <CopyIcon />
            </button>
          </span>
        </Step>
      </ol>
    </div>
  );
}

function Step({ n, title, children }: { n: number; title: string; children: ReactNode }) {
  return (
    <li className="flex gap-4">
      <span className="grid size-7 shrink-0 place-items-center rounded-full bg-nomex text-body font-semibold text-[#17120a]">{n}</span>
      <div className="min-w-0">
        <p className="font-medium">{title}</p>
        <div className="mt-1 text-body text-muted">{children}</div>
      </div>
    </li>
  );
}
