// The selected training PC: who it is, the commands, and three tabs (overview, training log, events).
// Overview = status cards (the viewer's KPI row), then the budget, the curriculum and the machine.
import { lazy, Suspense, useState } from "react";
import { budgetView } from "../lib/budget";
import { ago, available, count, duration, evalVsNearest, hours, label, pausedFor, tone } from "../lib/fleet";
import type { Sample } from "../lib/history";
import type { Command, Pc } from "../lib/types";
import { BudgetStrip } from "./BudgetStrip";
import { EventList } from "./EventList";
import { DOT } from "./FleetList";
import { Meter, Panel, StageBar, Stat } from "./Metrics";
import { AlertIcon, PauseIcon, PingIcon, PlayIcon, StopIcon } from "./icons";

// Loaded only when the Log tab is opened: keeps it out of the first download (PageSpeed Insights "unused JavaScript", D262).
const LogView = lazy(() => import("./LogView").then((m) => ({ default: m.LogView })));

type Tab = "overview" | "log" | "events";

interface Props {
  pc: Pc;
  now: number;
  history: Sample[];
  busy: Command | null; // the command in flight for THIS PC
  onCommand: (cmd: Command) => void;
}

export function PcDetail({ pc, now, history, busy, onCommand }: Props) {
  const [tab, setTab] = useState<Tab>("overview");
  const st = pc.status;
  const can = available(pc);
  const t = tone(pc);
  const paused = st?.state === "paused";
  const tabs = [["overview", "Overview"], ["log", "Training log"], ["events", `Events · ${pc.events.length}`]] as const;

  return (
    <article aria-labelledby="pc-title" className="flex min-h-0 flex-col gap-2 lg:h-full">
      <header className="surface px-5 pt-4 pb-3">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div className="min-w-0">
            <p className="telemetry">Training PC</p>
            <div className="mt-1 flex items-center gap-2.5">
              <span className={`size-2.5 rounded-full ${DOT[t]} ${paused ? "beat" : ""}`} aria-hidden />
              <h2 id="pc-title" className="truncate text-figure font-semibold">{pc.name}</h2>
              <span className="chip" data-tone={t === "idle" ? undefined : t}>{label(pc)}</span>
            </div>
            <p className="mt-1.5 text-body text-muted">
              <span className="text-fg">{pc.address}</span> · {st?.os ?? "unknown system"} · last heard {ago(pc.last_seen, now)}
              {st?.run.dir && <> · run <span className="text-fg">{st.run.dir}</span></>}
            </p>
          </div>
          <div className="flex flex-wrap gap-2" role="toolbar" aria-label={`Commands for ${pc.name}`}>
            {paused ? (
              <button type="button" className="btn btn-primary" disabled={!can.resume || busy !== null} onClick={() => onCommand("resume")}>
                <PlayIcon /> {busy === "resume" ? "Resuming…" : "Resume training"}
              </button>
            ) : (
              <button type="button" className="btn btn-primary" disabled={!can.pause || busy !== null} onClick={() => onCommand("pause")}>
                <PauseIcon /> {busy === "pause" ? "Pausing…" : "Pause training"}
              </button>
            )}
            <button type="button" className="btn btn-danger" disabled={!can.stop || busy !== null} onClick={() => onCommand("stop")}>
              <StopIcon /> {busy === "stop" ? "Stopping…" : "Stop"}
            </button>
            <button type="button" className="btn" disabled={!can.ping || busy !== null} onClick={() => onCommand("ping")}>
              <PingIcon /> Ping
            </button>
          </div>
        </div>

        <nav className="mt-4 flex gap-1" role="tablist" aria-label="Views">
          {tabs.map(([id, text]) => (
            <button key={id} type="button" role="tab" id={`tab-${id}`} aria-selected={tab === id} aria-controls={`panel-${id}`}
              onClick={() => setTab(id)} className="pill-tab">
              {text}
            </button>
          ))}
        </nav>
      </header>

      <div id={`panel-${tab}`} role="tabpanel" aria-labelledby={`tab-${tab}`} className="min-h-0 flex-1 lg:overflow-y-auto">
        {tab === "overview" && <Overview pc={pc} now={now} history={history} />}
        {tab === "log" && <Suspense fallback={null}><LogView pc={pc.name} enabled={can.log} /></Suspense>}
        {tab === "events" && (
          <div className="surface p-5">
            <EventList events={[...pc.events].reverse()} empty="Nothing has happened on this PC yet." />
          </div>
        )}
      </div>
    </article>
  );
}

function Overview({ pc, now, history }: { pc: Pc; now: number; history: Sample[] }) {
  const st = pc.status;
  if (!st) return <div className="surface p-5 text-muted">Waiting for this PC's first report.</div>;
  const run = st.run;
  const budget = budgetView(st);
  const ev = evalVsNearest(run.eval);
  const gpu = st.machine.gpus[0];
  const ram = st.machine.ram_total_gb ? (100 * (st.machine.ram_used_gb ?? 0)) / st.machine.ram_total_gb : null;
  const gpuName = (g: { name: string }) => g.name.replace("NVIDIA GeForce ", "");

  return (
    <div className="grid grid-cols-1 gap-2 pb-2">
      {pc.connection !== "online" && (
        <Notice tone="bad" title={pc.connection === "offline" ? "No heartbeat" : "Disconnected"}>
          {pc.connection === "offline"
            ? "This PC has not reported for a while. The numbers below are its last report; it reconnects by itself when the network is back."
            : "SENTRY was closed, the PC restarted, or the hub restarted. It reconnects within 30 seconds if SENTRY is still running."}
        </Notice>
      )}
      {run.crashed && <Notice tone="bad" title="Training crashed">The training stopped with an error. Open the training log to see the traceback.</Notice>}
      {st.state === "paused" && (
        <Notice tone="warn" title={`Paused for ${duration(pausedFor(pc, now))}`}>
          Every training process is suspended (no CPU or GPU time; GPU memory stays allocated).{" "}
          {st.budget_paused
            ? "The training budget is paused too, so this pause costs no training time."
            : "The budget clock will be told as soon as the run folder exists."}
        </Notice>
      )}

      <div className="grid grid-cols-2 gap-2 md:grid-cols-3 xl:grid-cols-5">
        <Stat term="Progress" value={run.percent != null ? run.percent.toFixed(1) : "—"} unit={run.percent != null ? "%" : undefined}
          note={run.planned ? `${count(run.decisions)} of ${count(run.planned)} decisions` : "no plan yet"} />
        <Stat term="Speed" value={run.decisions_per_s != null ? count(run.decisions_per_s) : "—"} unit="decisions/s"
          note="last 10 minutes" series={history.map((h) => h.speed)} />
        <Stat term="Stage ends in" value={hours(run.stage_eta_h)}
          chip={run.stage ? <span className="chip" data-tone="accent">{run.stage}</span> : undefined}
          note={run.stage_planned ? `${count(run.stage_decisions)} of ${count(run.stage_planned)} in this stage` : undefined} />
        <Stat term="Validation" value={ev ? ev.model.toFixed(2) : "—"}
          chip={ev?.delta != null ? <span className="chip" data-tone={ev.delta >= 0 ? "ok" : "warn"}>{ev.delta >= 0 ? "+" : ""}{ev.delta.toFixed(2)}</span> : undefined}
          note={ev?.nearest != null ? `return · nearest rule ${ev.nearest.toFixed(2)}` : "no evaluation yet"} />
        <Stat term="GPU load" value={gpu?.util_pct != null ? gpu.util_pct.toFixed(0) : "—"} unit={gpu?.util_pct != null ? "%" : undefined}
          note={gpu ? gpuName(gpu) : "no NVIDIA GPU found"} series={history.map((h) => h.gpu)} max={100} stroke="text-info" />
      </div>

      {budget ? <BudgetStrip view={budget} /> : (
        <div className="surface border-dashed p-5 text-body text-muted">
          {st.state === "watching" ? "Watching only: no run found yet in experiments/." : "The run's plan appears after its first progress report."}
        </div>
      )}

      <div className="grid grid-cols-1 gap-2 xl:grid-cols-2">
        {run.stages && run.stages.length > 0 && (
          <Panel id="stages-title" title="Curriculum" aside={`${run.percent?.toFixed(1) ?? "—"} % of the plan`}>
            <StageBar stages={run.stages} current={run.stage} />
            {run.message && <p className="mt-4 truncate text-label text-faint" title={run.message}>{run.message}</p>}
          </Panel>
        )}

        <Panel id="machine-title" title="Machine">
          <div className="grid gap-4 sm:grid-cols-2">
            <Meter term="Processor" value={st.machine.cpu_pct} text={st.machine.cpu_pct != null ? `${st.machine.cpu_pct.toFixed(0)} %` : "—"} />
            <Meter term="Memory" value={ram} text={st.machine.ram_total_gb ? `${st.machine.ram_used_gb} of ${st.machine.ram_total_gb} GB` : "—"} />
            {st.machine.gpus.map((g, i) => (
              <Meter key={i} term={st.machine.gpus.length > 1 ? `GPU ${i + 1} memory` : "GPU memory"}
                value={g.mem_total_mb ? (100 * (g.mem_used_mb ?? 0)) / g.mem_total_mb : null}
                text={`${g.mem_used_mb != null ? (g.mem_used_mb / 1024).toFixed(1) : "—"} of ${g.mem_total_mb != null ? (g.mem_total_mb / 1024).toFixed(1) : "—"} GB · ${g.temp_c ?? "—"} °C`}
                hot={(g.temp_c ?? 0) >= 85} />
            ))}
          </div>
          <dl className="mt-5 grid grid-cols-2 gap-x-6 gap-y-3 border-t border-line-soft pt-4 sm:grid-cols-4">
            <Field term="SENTRY up" value={duration(st.uptime_s)} />
            <Field term="Paused in total" value={duration(st.paused_s)} />
            <Field term="Process" value={st.pid != null ? `PID ${st.pid}` : "—"} />
            <Field term="Reports to" value={`${st.hubs} hub${st.hubs === 1 ? "" : "s"}`} />
          </dl>
          {!st.allowed.includes("stop") && <p className="mt-3 text-label text-muted">This PC does not accept a remote stop (configs/fleet.yaml).</p>}
        </Panel>
      </div>
    </div>
  );
}

/** A notice card. "bad" carries the hazard band (D205): a state an admin must see at a glance. */
function Notice({ tone, title, children }: { tone: "warn" | "bad"; title: string; children: React.ReactNode }) {
  const bad = tone === "bad";
  return (
    <div role={bad ? "alert" : "status"} className={`surface overflow-hidden ${bad ? "border-danger/50" : "border-warning/50"}`}>
      {bad && <div className="hazard h-1.5" aria-hidden />}
      <div className="flex gap-3 px-5 py-3.5">
        <AlertIcon className={`mt-0.5 shrink-0 ${bad ? "text-danger" : "text-warning"}`} />
        <p className="text-body">
          <strong className={`font-medium ${bad ? "text-danger" : "text-warning"}`}>{title}.</strong> {children}
        </p>
      </div>
    </div>
  );
}

function Field({ term, value }: { term: string; value: string }) {
  return (
    <div className="min-w-0">
      <dt className="telemetry">{term}</dt>
      <dd className="mt-1 truncate text-body font-medium">{value}</dd>
    </div>
  );
}
