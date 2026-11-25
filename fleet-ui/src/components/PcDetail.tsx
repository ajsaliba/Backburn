// The selected training PC: who it is, the commands, and three tabs (overview, training log, events).
import { useState } from "react";
import { budgetView } from "../lib/budget";
import { ago, available, count, duration, evalVsNearest, hours, label, tone } from "../lib/fleet";
import type { Sample } from "../lib/history";
import type { Command, Pc } from "../lib/types";
import { BudgetStrip } from "./BudgetStrip";
import { EventList } from "./EventList";
import { DOT, TEXT } from "./FleetList";
import { LogView } from "./LogView";
import { Meter, Metric, StageBar } from "./Metrics";
import { AlertIcon, PauseIcon, PingIcon, PlayIcon, StopIcon } from "./icons";

type Tab = "overview" | "log" | "events";

interface Props {
  pc: Pc;
  now: number;
  history: Sample[];
  busy: Command | null;
  onCommand: (cmd: Command) => void;
}

export function PcDetail({ pc, now, history, busy, onCommand }: Props) {
  const [tab, setTab] = useState<Tab>("overview");
  const st = pc.status;
  const can = available(pc);
  const t = tone(pc);
  const paused = st?.state === "paused";

  return (
    <article aria-labelledby="pc-title" className="flex min-h-0 flex-col lg:h-full">
      <header className="border-b border-line px-4 pt-4 lg:px-6">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div className="min-w-0">
            <div className="flex items-center gap-2.5">
              <span className={`size-2.5 rounded-full ${DOT[t]} ${paused ? "beat" : ""}`} aria-hidden />
              <h2 id="pc-title" className="truncate text-xl font-semibold tracking-tight">{pc.name}</h2>
              <span className={`text-sm ${TEXT[t]}`}>{label(pc)}</span>
            </div>
            <p className="mt-1 text-sm text-muted">
              {pc.address}
              <span className="text-faint"> on </span>
              {st?.os ?? "an unknown system"}
              <span className="text-faint">, last heard {ago(pc.last_seen, now)}</span>
            </p>
          </div>
          <div className="flex flex-wrap gap-2" role="toolbar" aria-label={`Commands for ${pc.name}`}>
            {paused ? (
              <button type="button" className="btn btn-primary" disabled={!can.resume || busy === "resume"} onClick={() => onCommand("resume")}>
                <PlayIcon /> {busy === "resume" ? "Resuming…" : "Resume training"}
              </button>
            ) : (
              <button type="button" className="btn btn-primary" disabled={!can.pause || busy === "pause"} onClick={() => onCommand("pause")}>
                <PauseIcon /> {busy === "pause" ? "Pausing…" : "Pause training"}
              </button>
            )}
            <button type="button" className="btn btn-danger" disabled={!can.stop || busy === "stop"} onClick={() => onCommand("stop")}>
              <StopIcon /> Stop
            </button>
            <button type="button" className="btn" disabled={!can.ping || busy === "ping"} onClick={() => onCommand("ping")}>
              <PingIcon /> Ping
            </button>
          </div>
        </div>

        <nav className="mt-4 flex gap-1" role="tablist" aria-label="Views">
          {([["overview", "Overview"], ["log", "Training log"], ["events", `Events (${pc.events.length})`]] as const).map(([id, text]) => (
            <button key={id} type="button" role="tab" aria-selected={tab === id} aria-controls={`panel-${id}`}
              onClick={() => setTab(id)}
              className={`-mb-px border-b-2 px-3 pb-2.5 text-sm ${tab === id ? "border-accent font-medium text-text" : "border-transparent text-muted hover:text-text"}`}>
              {text}
            </button>
          ))}
        </nav>
      </header>

      <div id={`panel-${tab}`} role="tabpanel" className="min-h-0 flex-1 px-4 py-5 lg:overflow-y-auto lg:px-6">
        {tab === "overview" && <Overview pc={pc} history={history} />}
        {tab === "log" && <LogView pc={pc.name} enabled={can.log} />}
        {tab === "events" && <EventList events={[...pc.events].reverse()} empty="Nothing has happened on this PC yet." />}
      </div>
    </article>
  );
}

function Overview({ pc, history }: { pc: Pc; history: Sample[] }) {
  const st = pc.status;
  if (!st) return <p className="text-muted">Waiting for this PC's first report.</p>;
  const run = st.run;
  const budget = budgetView(st);
  const ev = evalVsNearest(run.eval);
  const gpu = st.machine.gpus[0];
  const ram = st.machine.ram_total_gb ? (100 * (st.machine.ram_used_gb ?? 0)) / st.machine.ram_total_gb : null;

  return (
    <div className="mx-auto grid max-w-[90rem] grid-cols-1 gap-5">
      {pc.connection !== "online" && (
        <Notice tone="bad">
          {pc.connection === "offline"
            ? "This PC has not reported for a while. The numbers below are its last report; it reconnects by itself when the network is back."
            : "This PC is disconnected: SENTRY was closed, the PC restarted, or the hub restarted. It reconnects within 30 seconds if SENTRY is still running."}
        </Notice>
      )}
      {run.crashed && <Notice tone="bad">The training stopped with an error. Open the training log to see the traceback.</Notice>}
      {st.state === "paused" && (
        <Notice tone="warn">
          Paused for {duration(st.paused_since ? Date.now() / 1000 - st.paused_since : null)}. Every training process is
          suspended (no CPU or GPU time; GPU memory stays allocated).{" "}
          {st.budget_paused
            ? "The training budget is paused too, so this pause costs no training time."
            : "The budget clock will be told as soon as the run folder exists."}
        </Notice>
      )}

      {budget ? <BudgetStrip view={budget} /> : (
        <p className="rounded-lg border border-dashed border-line p-4 text-sm text-muted">
          {st.state === "watching" ? "Watching only: no run found yet in experiments/." : "The run's plan appears after its first progress report."}
        </p>
      )}

      {run.stages && run.stages.length > 0 && (
        <section aria-labelledby="stages-title" className="rounded-lg border border-line bg-panel p-4">
          <div className="mb-3 flex items-baseline justify-between gap-2">
            <h3 id="stages-title" className="text-sm font-semibold">Curriculum</h3>
            <p className="text-sm text-muted">{count(run.decisions)} of {count(run.planned)} decisions ({run.percent?.toFixed(1) ?? "—"}%)</p>
          </div>
          <StageBar stages={run.stages} current={run.stage} />
        </section>
      )}

      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <Metric term="Speed" value={run.decisions_per_s != null ? `${count(run.decisions_per_s)} /s` : "—"}
          note="decisions per second, last 10 min" series={history.map((h) => h.speed)} />
        <Metric term="Current stage ends in" value={hours(run.eta_h)} note={run.stage ? `stage ${run.stage}` : undefined} />
        <Metric term="Last validation return" value={ev ? ev.model.toFixed(2) : "—"}
          note={ev?.nearest != null ? `nearest rule ${ev.nearest.toFixed(2)} (${(ev.delta ?? 0) >= 0 ? "+" : ""}${(ev.delta ?? 0).toFixed(2)})` : "no evaluation yet"}
          noteTone={ev?.delta == null ? undefined : ev.delta >= 0 ? "text-ok" : "text-warn"} />
        <Metric term="GPU load" value={gpu?.util_pct != null ? `${gpu.util_pct.toFixed(0)}%` : "—"}
          note={gpu ? gpu.name.replace("NVIDIA GeForce ", "") : "no NVIDIA GPU found"} series={history.map((h) => h.gpu)} max={100} />
      </div>

      <section aria-labelledby="machine-title" className="rounded-lg border border-line bg-panel p-4">
        <h3 id="machine-title" className="mb-3 text-sm font-semibold">Machine</h3>
        <div className="grid gap-4 sm:grid-cols-2">
          <Meter term="Processor" value={st.machine.cpu_pct} text={st.machine.cpu_pct != null ? `${st.machine.cpu_pct.toFixed(0)}%` : "—"} />
          <Meter term="Memory" value={ram} text={st.machine.ram_total_gb ? `${st.machine.ram_used_gb} of ${st.machine.ram_total_gb} GB` : "—"} />
          {st.machine.gpus.map((g, i) => (
            <Meter key={i} term={`GPU memory, ${g.name.replace("NVIDIA GeForce ", "")}`}
              value={g.mem_total_mb ? (100 * (g.mem_used_mb ?? 0)) / g.mem_total_mb : null}
              text={`${g.mem_used_mb != null ? (g.mem_used_mb / 1024).toFixed(1) : "—"} of ${g.mem_total_mb != null ? (g.mem_total_mb / 1024).toFixed(1) : "—"} GB, ${g.temp_c ?? "—"} °C`}
              hot={(g.temp_c ?? 0) >= 85} />
          ))}
        </div>
        <dl className="mt-4 grid grid-cols-2 gap-x-6 gap-y-2 border-t border-line-soft pt-3 text-sm sm:grid-cols-4">
          <Field term="SENTRY running for" value={duration(st.uptime_s)} />
          <Field term="Paused in total" value={duration(st.paused_s)} />
          <Field term="Process" value={st.pid != null ? `PID ${st.pid}` : "—"} />
          <Field term="Reports to" value={`${st.hubs} hub${st.hubs === 1 ? "" : "s"}`} />
        </dl>
        {run.message && <p className="mt-3 truncate font-mono text-xs text-faint" title={run.message}>{run.message}</p>}
        {!st.allowed.includes("stop") && <p className="mt-2 text-xs text-muted">This PC does not accept a remote stop (configs/fleet.yaml).</p>}
      </section>
    </div>
  );
}

function Notice({ tone, children }: { tone: "warn" | "bad"; children: React.ReactNode }) {
  const cls = tone === "bad" ? "border-bad/50 bg-bad/10" : "border-warn/50 bg-warn/10";
  return (
    <p className={`flex gap-2.5 rounded-lg border px-3.5 py-2.5 text-sm ${cls}`}>
      <AlertIcon className={`mt-0.5 shrink-0 ${tone === "bad" ? "text-bad" : "text-warn"}`} />
      <span>{children}</span>
    </p>
  );
}

function Field({ term, value }: { term: string; value: string }) {
  return (
    <div className="min-w-0">
      <dt className="term">{term}</dt>
      <dd className="truncate">{value}</dd>
    </div>
  );
}
