// LOOKOUT (D228): one page. Header (hub, how PCs connect, counts) · a card per training PC · the event feed.
// All data comes from WATCHTOWER's event stream (useFleet); buttons send commands (sendCommand) and show the reply.
import { useCallback, useEffect, useState } from "react";
import { ConfirmDialog } from "./components/ConfirmDialog";
import { EventFeed } from "./components/EventFeed";
import { HubBar } from "./components/HubBar";
import { LogDrawer } from "./components/LogDrawer";
import { PcCard } from "./components/PcCard";
import { sendCommand, useFleet } from "./lib/api";
import type { Command } from "./lib/types";

interface Toast {
  ok: boolean;
  text: string;
}

export default function App() {
  const { snap, stream } = useFleet();
  const [toast, setToast] = useState<Toast | null>(null);
  const [confirm, setConfirm] = useState<string | null>(null); // PC waiting for "really stop?"
  const [logPc, setLogPc] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null); // "pc:cmd" while a command is on its way

  useEffect(() => {
    if (!toast) return;
    const t = window.setTimeout(() => setToast(null), 5000);
    return () => window.clearTimeout(t);
  }, [toast]);

  const run = useCallback(async (pc: string, cmd: Command) => {
    if (cmd === "stop") return setConfirm(pc);
    if (cmd === "log") return setLogPc(pc);
    setBusy(`${pc}:${cmd}`);
    const reply = await sendCommand(pc, cmd);
    setBusy(null);
    setToast({ ok: reply.ok, text: `${pc} · ${cmd}: ${reply.message}` });
  }, []);

  const confirmStop = useCallback(async () => {
    const pc = confirm;
    setConfirm(null);
    if (!pc) return;
    setBusy(`${pc}:stop`);
    const reply = await sendCommand(pc, "stop");
    setBusy(null);
    setToast({ ok: reply.ok, text: `${pc} · stop: ${reply.message}` });
  }, [confirm]);

  return (
    <div className="min-h-screen">
      <HubBar snap={snap} stream={stream} />
      <main className="mx-auto grid max-w-7xl gap-6 px-4 py-6 lg:grid-cols-[1fr_20rem]">
        <section aria-label="Training PCs" className="grid content-start gap-4 md:grid-cols-2">
          {snap && snap.pcs.length === 0 && <EmptyState addresses={snap.hub.addresses} port={snap.hub.link_port} />}
          {!snap && <p className="text-muted">Connecting to WATCHTOWER…</p>}
          {snap?.pcs.map((pc) => (
            <PcCard key={pc.name} pc={pc} now={snap.time} busy={busy} onCommand={run} />
          ))}
        </section>
        <EventFeed snap={snap} />
      </main>

      {toast && (
        <div
          role="status"
          className={`fixed bottom-4 left-1/2 z-30 max-w-[calc(100%-2rem)] -translate-x-1/2 rounded-md border bg-panel px-4 py-2 text-sm shadow-lg ${
            toast.ok ? "border-ok" : "border-bad"
          }`}
        >
          {toast.text}
        </div>
      )}
      {confirm && (
        <ConfirmDialog
          title={`Stop training on ${confirm}?`}
          body="The run gets an interrupt and is killed if it has not ended within the grace time. A stopped run cannot be resumed: a new run starts from zero. The checkpoints already saved are kept."
          action="Stop training"
          onConfirm={confirmStop}
          onCancel={() => setConfirm(null)}
        />
      )}
      {logPc && <LogDrawer pc={logPc} onClose={() => setLogPc(null)} />}
    </div>
  );
}

function EmptyState({ addresses, port }: { addresses: string[]; port: number }) {
  const ip = addresses[0] ?? "<this PC's IP>";
  return (
    <div className="rounded-lg border border-dashed bg-panel p-6 md:col-span-2">
      <h2 className="text-lg font-medium">No training PC has connected yet</h2>
      <p className="mt-2 text-sm text-muted">On each training PC, in the package folder, start the training through SENTRY:</p>
      <pre className="mt-3 overflow-x-auto rounded bg-panel-2 p-3 font-mono text-sm">sentry.cmd -Hub {ip} -Seed 0</pre>
      <p className="mt-3 text-sm text-muted">
        Both PCs need the same <code className="font-mono">.fleet-token</code> file, and this PC's firewall must let
        TCP port {port} in.
      </p>
    </div>
  );
}
