// LOOKOUT (D228, look D252): master-detail console in the viewer's layout (floating surfaces 8 px apart). Left: the
// fleet in numbers, one row per training PC, and the fleet's events. Right: the selected PC with its commands and tabs.
// All data comes from WATCHTOWER's event stream; commands answer in a toast.
import { lazy, Suspense, useCallback, useEffect, useMemo, useState } from "react";
import { EventList } from "./components/EventList";
import { FleetList } from "./components/FleetList";
import { HelpDialog } from "./components/HelpDialog";
import { PcDetail } from "./components/PcDetail";
import { TopBar } from "./components/TopBar";
import { DEMO, helpSeen, markHelpSeen, sendCommand, useFleet, useNow, useTheme } from "./lib/api";
import { feed, replyTone, summary, type ReplyTone } from "./lib/fleet";
import type { Command } from "./lib/types";

// Loaded only when someone presses Stop: keeps it out of the first download (PageSpeed Insights "unused JavaScript", D262).
const StopDialog = lazy(() => import("./components/StopDialog").then((m) => ({ default: m.StopDialog })));
// Only before the first training PC connects (never in the website demo): also loaded on demand.
const GettingStarted = lazy(() => import("./components/GettingStarted").then((m) => ({ default: m.GettingStarted })));

interface Toast {
  id: number;
  tone: ReplyTone;
  pc: string;
  text: string;
}

const TOAST_BAR: Record<ReplyTone, string> = { ok: "bg-success", pending: "bg-faint", bad: "bg-danger" };
const TOAST_MS: Record<ReplyTone, number> = { ok: 4000, pending: 7000, bad: 9000 };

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
  const [busy, setBusy] = useState<Record<string, Command>>({}); // the command in flight, per PC
  const [help, setHelp] = useState(() => !helpSeen());

  const pcs = useMemo(() => snap?.pcs ?? [], [snap]);
  const pc = pcs.find((p) => p.name === selected) ?? pcs[0] ?? null;
  const counts = summary(snap);

  const select = useCallback((name: string) => {
    setSelected(name);
    window.history.replaceState(null, "", `#pc=${encodeURIComponent(name)}`); // a reload keeps the selection
  }, []);

  useEffect(() => {
    if (pc && pc.name !== selected) select(pc.name); // the chosen PC is gone (or none yet): show the first
  }, [pc, selected, select]);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const typing = e.target instanceof HTMLElement && e.target.closest("input, textarea, dialog");
      if (e.key === "?" && !typing) setHelp(true);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  const closeHelp = useCallback(() => {
    setHelp(false);
    markHelpSeen();
  }, []);

  const toast = useCallback((tone: ReplyTone, pcName: string, text: string) => {
    const id = Date.now() + Math.random();
    setToasts((t) => [...t.slice(-3), { id, tone, pc: pcName, text }]);
    window.setTimeout(() => setToasts((t) => t.filter((x) => x.id !== id)), TOAST_MS[tone]);
  }, []);

  const run = useCallback(async (name: string, cmd: Command) => {
    setBusy((b) => ({ ...b, [name]: cmd }));
    const reply = await sendCommand(name, cmd);
    setBusy(({ [name]: _done, ...rest }) => rest);
    const tone = replyTone(reply);
    // the PC's own words ("paused (14 processes suspended); the 72-h budget clock is paused too")
    toast(tone, name, tone === "pending" ? `${capital(cmd)} sent; waiting for ${name} to answer. It may still act.` : `${capital(reply.message)}.`);
  }, [toast]);

  const onCommand = useCallback((cmd: Command) => {
    if (!pc) return;
    if (cmd === "stop") setStopping(pc.name);
    else void run(pc.name, cmd);
  }, [pc, run]);

  return (
    <div className="flex min-h-screen flex-col lg:h-screen">
      <TopBar snap={snap} stream={stream} theme={theme} onTheme={setTheme} onHelp={() => setHelp(true)} />
      {DEMO && (
        <div role="note" className="mx-2 mt-2 overflow-hidden rounded-xl border border-accent/50 bg-[var(--tint-active)]">
          <p className="px-4 py-2 text-body">
            <strong className="font-medium text-accent-ink">Demo.</strong> These three training PCs are simulated in your
            browser (one second = one training minute). Pause, Resume, Stop and Log work, but they only change this demo;
            reload to start over. On a real setup LOOKOUT runs on the admin PC, next to WATCHTOWER.{" "}
            <a href="../" className="underline underline-offset-2">Back to the project</a>
          </p>
        </div>
      )}
      {stream === "lost" && (
        <div role="alert" className="mx-2 mt-2 overflow-hidden rounded-xl border border-danger/50 bg-danger/10">
          <div className="hazard h-1" aria-hidden />
          <p className="px-4 py-2 text-body">
            <strong className="font-medium text-danger">The page lost the hub.</strong> It reconnects by itself; the numbers
            below are the last ones received. Is WATCHTOWER still running?
          </p>
        </div>
      )}

      <div className="grid min-h-0 flex-1 grid-cols-1 gap-2 p-2 lg:grid-cols-[22rem_1fr]">
        <aside className="flex min-h-0 min-w-0 flex-col gap-2">
          <section aria-labelledby="fleet-title" className="surface flex min-h-0 flex-col py-4 lg:flex-1">
            <div className="flex items-baseline justify-between px-5">
              <h2 id="fleet-title" className="section-title">Training PCs</h2>
              <span className="text-label text-muted">{counts.total} connected or seen</span>
            </div>
            <dl className="mx-5 mt-3 mb-3 grid grid-cols-4 gap-1 rounded-xl border border-line-soft p-1">
              <Count term="Online" value={`${counts.online}/${counts.total}`} />
              <Count term="Training" value={counts.running} tone={counts.running ? "text-success" : undefined} />
              <Count term="Paused" value={counts.paused} tone={counts.paused ? "text-warning" : undefined} />
              <Count term="Alerts" value={counts.attention} tone={counts.attention ? "text-danger" : undefined} />
            </dl>
            <div className="min-h-0 overflow-y-auto">
              {snap && pcs.length > 0 && <FleetList pcs={pcs} selected={pc?.name ?? null} onSelect={select} />}
              {snap && pcs.length === 0 && <p className="px-5 py-2 text-body text-muted">No training PC yet.</p>}
              {!snap && <p className="px-5 py-2 text-body text-muted">Waiting for the hub…</p>}
            </div>
          </section>
          <section aria-labelledby="fleet-events" className="surface hidden max-h-[38%] min-h-0 flex-col pt-4 lg:flex">
            <h2 id="fleet-events" className="section-title px-5 pb-3">Fleet events</h2>
            <div className="min-h-0 overflow-y-auto px-5 pb-4">
              <EventList events={feed(snap, 40)} empty="Nothing yet." showPc />
            </div>
          </section>
        </aside>

        <main className="min-w-0 lg:min-h-0 lg:overflow-hidden">
          {pc && snap ? (
            <PcDetail key={pc.name} pc={pc} now={now} history={history[pc.name] ?? []} busy={busy[pc.name] ?? null} onCommand={onCommand} />
          ) : snap ? (
            <Suspense fallback={null}>
              <GettingStarted addresses={snap.hub.addresses} port={snap.hub.link_port} />
            </Suspense>
          ) : null}
        </main>
      </div>

      <div className="pointer-events-none fixed right-4 bottom-4 z-30 grid w-[min(26rem,calc(100%-2rem))] gap-2" aria-live="polite">
        {toasts.map((t) => (
          <div key={t.id} role="status" className="surface rise pointer-events-auto flex overflow-hidden rounded-xl">
            <span className={`w-1 shrink-0 ${TOAST_BAR[t.tone]}`} aria-hidden />
            <div className="px-4 py-3">
              <p className="telemetry">{t.pc} · {t.tone === "ok" ? "done" : t.tone === "pending" ? "waiting" : "not done"}</p>
              <p className="mt-0.5 text-body">{t.text}</p>
            </div>
          </div>
        ))}
      </div>

      {stopping && (
        <Suspense fallback={null}>
          <StopDialog pc={stopping} onCancel={() => setStopping(null)}
            onConfirm={() => { const name = stopping; setStopping(null); void run(name, "stop"); }} />
        </Suspense>
      )}
      {help && <HelpDialog onClose={closeHelp} />}
    </div>
  );
}

function capital(s: string): string {
  return s ? s[0].toUpperCase() + s.slice(1) : s;
}

function Count({ term, value, tone }: { term: string; value: number | string; tone?: string }) {
  return (
    <div className="rounded-lg px-2 py-1.5 text-center">
      <dt className="telemetry text-[9.5px]">{term}</dt>
      <dd className={`mt-0.5 text-title font-semibold tabular-nums ${tone ?? ""}`}>{value}</dd>
    </div>
  );
}
