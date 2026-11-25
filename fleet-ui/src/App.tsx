// LOOKOUT (D228): master-detail console. Left: the fleet (one row per training PC) and the fleet's events. Right: the
// selected PC with its commands and tabs. All data comes from WATCHTOWER's event stream; commands answer in a toast.
import { useCallback, useEffect, useMemo, useState } from "react";
import { EventList } from "./components/EventList";
import { FleetList } from "./components/FleetList";
import { CopyIcon } from "./components/icons";
import { PcDetail } from "./components/PcDetail";
import { StopDialog } from "./components/StopDialog";
import { TopBar } from "./components/TopBar";
import { sendCommand, useFleet, useNow, useTheme } from "./lib/api";
import { feed } from "./lib/fleet";
import type { Command } from "./lib/types";

interface Toast {
  id: number;
  ok: boolean;
  text: string;
}

function hashPc(): string | null {
  const m = window.location.hash.match(/pc=([^&]+)/);
  return m ? decodeURIComponent(m[1]) : null;
}

export default function App() {
  const { snap, stream, history } = useFleet();
  const now = useNow();
  const [theme, setTheme] = useTheme();
  const [selected, setSelected] = useState<string | null>(hashPc);
  const [toasts, setToasts] = useState<Toast[]>([]);
  const [stopping, setStopping] = useState<string | null>(null);
  const [busy, setBusy] = useState<Command | null>(null);

  const pcs = useMemo(() => snap?.pcs ?? [], [snap]);
  const pc = pcs.find((p) => p.name === selected) ?? pcs[0] ?? null;

  useEffect(() => {
    if (pc && pc.name !== selected) setSelected(pc.name);
  }, [pc, selected]);

  const select = useCallback((name: string) => {
    setSelected(name);
    window.history.replaceState(null, "", `#pc=${encodeURIComponent(name)}`); // a reload keeps the selection
  }, []);

  const toast = useCallback((ok: boolean, text: string) => {
    const id = Date.now() + Math.random();
    setToasts((t) => [...t.slice(-3), { id, ok, text }]);
    window.setTimeout(() => setToasts((t) => t.filter((x) => x.id !== id)), ok ? 4000 : 8000);
  }, []);

  const run = useCallback(async (name: string, cmd: Command) => {
    setBusy(cmd);
    const reply = await sendCommand(name, cmd);
    setBusy(null);
    toast(reply.ok, `${name}: ${capital(reply.message)}${reply.ok ? "." : ""}`); // the PC's own words ("paused (14 processes suspended)…")
  }, [toast]);

  const onCommand = useCallback((cmd: Command) => {
    if (!pc) return;
    if (cmd === "stop") setStopping(pc.name);
    else void run(pc.name, cmd);
  }, [pc, run]);

  return (
    <div className="flex min-h-screen flex-col lg:h-screen">
      <TopBar snap={snap} stream={stream} theme={theme} onTheme={setTheme} />
      {stream === "lost" && (
        <p role="alert" className="border-b border-bad/40 bg-bad/10 px-6 py-2 text-sm">
          The page lost the hub. It reconnects by itself; the numbers below are the last ones received. Is WATCHTOWER still running?
        </p>
      )}

      <div className="grid min-h-0 flex-1 grid-cols-1 lg:grid-cols-[22rem_1fr]">
        <aside className="flex min-h-0 min-w-0 flex-col border-b border-line bg-panel lg:border-r lg:border-b-0">
          <div className="flex items-baseline justify-between px-4 pt-4 pb-2">
            <h2 className="text-sm font-semibold">Training PCs</h2>
            <span className="text-xs text-faint">{pcs.length} connected or seen</span>
          </div>
          {snap && pcs.length > 0 && <FleetList pcs={pcs} selected={pc?.name ?? null} onSelect={select} />}
          {!snap && <p className="px-4 py-3 text-sm text-muted">Waiting for the hub…</p>}
          <section aria-labelledby="fleet-events" className="mt-auto hidden max-h-[40%] min-h-0 flex-col border-t border-line lg:flex">
            <h2 id="fleet-events" className="px-4 pt-3 pb-2 text-sm font-semibold">Fleet events</h2>
            <div className="min-h-0 overflow-y-auto px-4 pb-4">
              <EventList events={feed(snap, 40)} empty="Nothing yet." showPc />
            </div>
          </section>
        </aside>

        <main className="min-w-0 bg-bg lg:min-h-0 lg:overflow-hidden">
          {pc && snap ? (
            <PcDetail key={pc.name} pc={pc} now={now} history={history[pc.name] ?? []} busy={busy} onCommand={onCommand} />
          ) : snap ? (
            <GettingStarted addresses={snap.hub.addresses} port={snap.hub.link_port} />
          ) : null}
        </main>
      </div>

      <div className="pointer-events-none fixed right-4 bottom-4 z-30 grid w-[min(26rem,calc(100%-2rem))] gap-2" aria-live="polite">
        {toasts.map((t) => (
          <p key={t.id} role="status"
            className={`pointer-events-auto rounded-lg border bg-raised px-4 py-3 text-sm shadow-lg ${t.ok ? "border-ok/60" : "border-bad/70"}`}>
            {t.text}
          </p>
        ))}
      </div>

      {stopping && (
        <StopDialog pc={stopping} onCancel={() => setStopping(null)}
          onConfirm={() => { const name = stopping; setStopping(null); void run(name, "stop"); }} />
      )}
    </div>
  );
}

function capital(s: string): string {
  return s ? s[0].toUpperCase() + s.slice(1) : s;
}

function GettingStarted({ addresses, port }: { addresses: string[]; port: number }) {
  const ip = addresses[0] ?? "<this PC's IP address>";
  const command = `sentry.cmd -Hub ${ip} -Seed 0`;
  return (
    <div className="mx-auto max-w-2xl px-6 py-12">
      <h2 className="text-2xl font-semibold tracking-tight">No training PC has connected yet</h2>
      <p className="mt-2 text-muted">Three steps connect a training PC to this hub.</p>
      <ol className="mt-6 grid gap-5">
        <Step n={1} title="Give the PC the fleet token">
          Copy the <code className="font-mono text-sm">.fleet-token</code> file from this PC's repository folder into the
          training PC's package folder. Without the same token the hub refuses the PC.
        </Step>
        <Step n={2} title={`Let port ${port} in`}>
          <code className="font-mono text-sm">deploy\fleet\watchtower.cmd</code> asks Windows once for this. The PC must
          reach one of these addresses: {addresses.length ? addresses.join(", ") : "no network address was found"}.
        </Step>
        <Step n={3} title="Start the training through SENTRY">
          In the training PC's package folder:
          <span className="mt-2 flex items-center gap-2 rounded-md border border-line bg-sunken px-3 py-2 font-mono text-sm">
            <span className="flex-1 truncate">{command}</span>
            <button type="button" className="text-faint hover:text-text" title="Copy the command" aria-label="Copy the command"
              onClick={() => void navigator.clipboard?.writeText(command)}>
              <CopyIcon />
            </button>
          </span>
        </Step>
      </ol>
    </div>
  );
}

function Step({ n, title, children }: { n: number; title: string; children: React.ReactNode }) {
  return (
    <li className="flex gap-4">
      <span className="grid size-7 shrink-0 place-items-center rounded-full border border-line text-sm font-semibold text-accent">{n}</span>
      <div>
        <p className="font-medium">{title}</p>
        <div className="mt-1 text-sm text-muted">{children}</div>
      </div>
    </li>
  );
}
