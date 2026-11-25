// One training PC: state badge, run progress, last evaluation, machine load, and the command buttons.
import { ago, available, count, duration, hours, label, pct, tone, type Tone } from "../lib/fleet";
import type { Command, Pc, RunSummary } from "../lib/types";

const TONE: Record<Tone, string> = {
  ok: "border-ok/50 text-ok",
  warn: "border-warn/60 text-warn",
  bad: "border-bad/70 text-bad",
  idle: "border-line text-muted",
};
const BUTTONS: { cmd: Command; text: string; danger?: boolean }[] = [
  { cmd: "pause", text: "Pause" },
  { cmd: "resume", text: "Resume" },
  { cmd: "stop", text: "Stop", danger: true },
  { cmd: "log", text: "Log" },
  { cmd: "ping", text: "Ping" },
];

interface Props {
  pc: Pc;
  now: number;
  busy: string | null;
  onCommand: (pc: string, cmd: Command) => void;
}

export function PcCard({ pc, now, busy, onCommand }: Props) {
  const st = pc.status;
  const run = st?.run ?? {};
  const can = available(pc);
  const t = tone(pc);
  return (
    <article className={`flex flex-col gap-4 rounded-lg border bg-panel p-4 ${t === "bad" ? "border-bad/60" : ""}`}>
      <header className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <h2 className="truncate text-base font-semibold">{pc.name}</h2>
          <p className="truncate text-xs text-muted">
            {pc.address} · {st?.os ?? "…"} · seen {ago(pc.last_seen, now)}
          </p>
        </div>
        <span className={`shrink-0 rounded-full border px-2.5 py-0.5 text-xs font-medium ${TONE[t]}`}>{label(pc)}</span>
      </header>

      <div>
        <div className="flex items-baseline justify-between text-sm">
          <span className="label">run {run.dir ? <span className="normal-case tracking-normal">{run.dir}</span> : "not found yet"}</span>
          <span className="font-medium">{run.percent != null ? `${run.percent.toFixed(1)} %` : "—"}</span>
        </div>
        <Bar value={pct(run.percent)} className={st?.state === "paused" ? "bg-warn" : "bg-accent"} label="run progress" />
        <dl className="mt-2 grid grid-cols-2 gap-x-4 gap-y-1 text-sm sm:grid-cols-3">
          <Field term="decisions" value={`${count(run.decisions)} / ${count(run.planned)}`} />
          <Field term="stage" value={run.stage ? `${run.stage} ${count(run.stage_decisions)}/${count(run.stage_planned)}` : "—"} />
          <Field term="speed" value={run.decisions_per_s != null ? `${count(run.decisions_per_s)} /s` : "—"} />
          <Field term="stage ETA" value={hours(run.eta_h)} />
          <Field term="uptime" value={duration(st?.uptime_s)} />
          <Field term="paused" value={duration(st?.paused_s)} />
          <Field term="deadline in" value={hours(run.deadline_h)} />
          <Field term="last eval (return)" value={evalText(run.eval)} wide />
        </dl>
        {run.message && <p className="mt-2 truncate font-mono text-xs text-muted" title={run.message}>{run.message}</p>}
        {run.crashed && <p className="mt-2 text-sm text-bad">The training crashed: open the log.</p>}
      </div>

      <Machine pc={pc} />

      <footer className="flex flex-wrap gap-2 border-t pt-3">
        {BUTTONS.map(({ cmd, text, danger }) => (
          <button
            key={cmd}
            type="button"
            className={`btn ${danger ? "btn-danger" : ""}`}
            disabled={!can[cmd] || busy === `${pc.name}:${cmd}`}
            onClick={() => onCommand(pc.name, cmd)}
          >
            {busy === `${pc.name}:${cmd}` ? "…" : text}
          </button>
        ))}
        {st && !st.allowed.includes("stop") && <span className="self-center text-xs text-muted">remote stop disabled on this PC</span>}
      </footer>
    </article>
  );
}

function evalText(e: RunSummary["eval"]): string {
  if (!e || e.return_mean == null) return "—";
  const nearest = e.baselines?.nearest;
  return nearest != null ? `${e.return_mean.toFixed(2)} (nearest ${nearest.toFixed(2)})` : e.return_mean.toFixed(2);
}

function Machine({ pc }: { pc: Pc }) {
  const m = pc.status?.machine;
  if (!m) return null;
  const ram = m.ram_total_gb ? (100 * (m.ram_used_gb ?? 0)) / m.ram_total_gb : null;
  return (
    <div className="grid gap-2 text-sm sm:grid-cols-2">
      <Meter term="CPU" value={m.cpu_pct} text={m.cpu_pct != null ? `${m.cpu_pct.toFixed(0)} %` : "—"} />
      <Meter term="RAM" value={ram} text={m.ram_total_gb ? `${m.ram_used_gb} / ${m.ram_total_gb} GB` : "—"} />
      {m.gpus.map((g, i) => (
        <Meter
          key={i}
          term={`GPU ${g.name.replace("NVIDIA GeForce ", "")}`}
          value={g.util_pct}
          text={`${g.util_pct ?? "—"} % · ${g.mem_used_mb != null ? (g.mem_used_mb / 1024).toFixed(1) : "—"} GB · ${g.temp_c ?? "—"} °C`}
          hot={(g.temp_c ?? 0) >= 85}
          wide
        />
      ))}
    </div>
  );
}

interface MeterProps {
  term: string;
  value: number | null;
  text: string;
  hot?: boolean;
  wide?: boolean;
}

function Meter({ term, value, text, hot = false, wide = false }: MeterProps) {
  return (
    <div className={wide ? "sm:col-span-2" : ""}>
      <div className="flex justify-between gap-2">
        <span className="label truncate">{term}</span>
        <span className={`shrink-0 text-xs ${hot ? "text-bad" : "text-muted"}`}>{text}</span>
      </div>
      <Bar value={pct(value)} className={hot ? "bg-bad" : "bg-water"} label={term} />
    </div>
  );
}

function Bar({ value, className, label: name }: { value: number; className: string; label: string }) {
  return (
    <div className="mt-1 h-1.5 overflow-hidden rounded-full bg-panel-2" role="progressbar" aria-label={name} aria-valuenow={Math.round(value)} aria-valuemin={0} aria-valuemax={100}>
      <div className={`h-full rounded-full transition-[width] duration-500 ${className}`} style={{ width: `${value}%` }} />
    </div>
  );
}

function Field({ term, value, wide = false }: { term: string; value: string; wide?: boolean }) {
  return (
    <div className={`min-w-0 ${wide ? "col-span-2" : ""}`}>
      <dt className="label">{term}</dt>
      <dd className="truncate">{value}</dd>
    </div>
  );
}
