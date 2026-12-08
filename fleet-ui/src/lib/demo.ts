// LOOKOUT's demo fleet for the public website (D253): a browser-only stand-in for WATCHTOWER, used when the page is
// built with `vite build --mode demo` (the site's `npm run build:lookout`). It never opens a network connection.
// It shows the same three fake training PCs as `scripts/fleet_demo.py`: one real second = one training minute, the real
// 72-h plan (D210), qadisha slower than the plan so the "budget ends before the plan" warning shows. Pause, Resume,
// Stop and Log only change this page's copy of the demo; a reload starts it over.
// All numbers here are demo values (assumptions for the show, not results): see docs/knowledge/assumptions.md.
import type { Command, CommandResult, FleetEvent, Pc, Reply, Snapshot, StageProgress, TrainingState } from "./types";

const TIMELAPSE = 60; // training seconds per real second (as fleet_demo.py)
const BUDGET_H = 72;
const STAGES: [string, number][] = [["calm", 1_944_000], ["windy", 3_888_000], ["full", 13_608_000]];
const PLANNED = STAGES.reduce((a, [, n]) => a + n, 0); // 19.44 M decisions = 72 h x 75 decisions/s
const COMMANDS: Command[] = ["ping", "status", "pause", "resume", "stop", "log"];
const LOG_EVERY_S = 5 * 60; // one rollout line per 5 training minutes
const EVAL_EVERY_H = 2; // one validation line per 2 training hours
// Validation returns of the demo (higher is better); `nearest` is the rule the model is shown against (hard rule 2).
const DEMO_BASELINES = { nearest: -1.2, do_nothing: -4.4 };

interface DemoPc {
  name: string;
  address: string;
  speed: number; // decisions per second
  cores: number;
  gpu: string;
  state: TrainingState;
  activeH: number; // training hours used (paused time not counted)
  pausedH: number; // training hours spent paused
  pausedSince: number | null; // unix seconds, demo clock
  startedAt: number;
  exitCode: number | null;
  events: FleetEvent[];
  replies: Reply[];
  log: string[];
  nextLogH: number;
  nextEvalH: number;
  warned: boolean;
}

// name, speed, hours already trained at the start (as fleet_demo.py PCS), and the demo machine.
const START: [string, number, number, string][] = [
  ["chouf", 78, 30, "NVIDIA GeForce RTX 4050 Laptop GPU"],
  ["barouk", 74, 26.5, "NVIDIA GeForce RTX 4060"],
  ["qadisha", 52, 12, "NVIDIA GeForce RTX 3050"],
];

/** The demo hub: call `tick()` once a second for a new snapshot, `command()` for a button. */
export class DemoFleet {
  private pcs: DemoPc[];
  private readonly started: number;
  private last: number;

  constructor(now = Date.now() / 1000) {
    this.started = now;
    this.last = now;
    this.pcs = START.map(([name, speed, head, gpu], i) => {
      const pc: DemoPc = {
        name, speed, gpu, address: `192.168.1.${21 + i}`, cores: [20, 16, 12][i], state: "running",
        activeH: head, pausedH: 0, pausedSince: null, startedAt: now - head * 3600, exitCode: null,
        events: [], replies: [], log: [], nextLogH: head, nextEvalH: Math.ceil(head / EVAL_EVERY_H) * EVAL_EVERY_H,
        warned: false,
      };
      event(pc, now, "INFO", `${name} connected from ${pc.address}`);
      event(pc, now, "INFO", `training running for ${head} h (resumed view)`);
      for (let k = 40; k > 0; k--) logRollout(pc, now - k * (LOG_EVERY_S / TIMELAPSE), head - (k * LOG_EVERY_S) / 3600);
      return pc;
    });
  }

  /** Advance the demo to `now` (unix seconds) and return the hub's snapshot. */
  tick(now = Date.now() / 1000): Snapshot {
    const dtH = (Math.max(0, now - this.last) * TIMELAPSE) / 3600;
    this.last = now;
    for (const pc of this.pcs) this.advance(pc, now, dtH);
    return this.snapshot(now);
  }

  /** One admin command, answered like a SENTRY would (after a short delay, like the network). */
  async command(name: string, cmd: Command): Promise<CommandResult> {
    await new Promise((r) => setTimeout(r, 250));
    const now = Date.now() / 1000;
    const pc = this.pcs.find((p) => p.name === name);
    if (!pc) return { ok: false, id: null, message: `no PC called ${name} in the demo` };
    const result = this.apply(pc, cmd, now);
    if (cmd !== "log") {
      pc.replies = [...pc.replies, { id: result.id, cmd, ok: result.ok, message: result.message, time: now }].slice(-20);
    }
    return result;
  }

  private apply(pc: DemoPc, cmd: Command, now: number): CommandResult {
    const id = `demo-${Math.round(now * 1000)}`;
    const live = pc.state === "running" || pc.state === "paused";
    switch (cmd) {
      case "ping":
        return { ok: true, id, message: "pong (demo PC, 0 ms)" };
      case "status":
        return { ok: true, id, message: `status sent: ${pc.state}, ${pc.activeH.toFixed(1)} h of ${BUDGET_H} h used` };
      case "log":
        return { ok: true, id, message: "log", data: { lines: pc.log.slice(-200) } };
      case "pause":
        if (pc.state !== "running") return { ok: false, id, message: `not training (${pc.state}), nothing to pause` };
        pc.state = "paused";
        pc.pausedSince = now;
        event(pc, now, "WARNING", "paused by an admin (demo)");
        logLine(pc, now, "WARNING", "SENTRY", "training paused; the 72-h budget clock is paused too");
        return { ok: true, id, message: "paused (14 processes suspended); the 72-h budget clock is paused too" };
      case "resume":
        if (pc.state !== "paused") return { ok: false, id, message: `not paused (${pc.state})` };
        pc.state = "running";
        pc.pausedSince = null;
        event(pc, now, "INFO", "resumed by an admin (demo)");
        logLine(pc, now, "INFO", "SENTRY", "training resumed; the budget clock runs again");
        return { ok: true, id, message: "resumed; the budget clock runs again" };
      case "stop":
        if (!live) return { ok: false, id, message: `not training (${pc.state}), nothing to stop` };
        pc.state = "stopping";
        pc.pausedSince = null;
        event(pc, now, "WARNING", "stop requested by an admin (demo)");
        logLine(pc, now, "WARNING", "COMMANDER", "stop requested: saving a checkpoint, then exiting");
        setTimeout(() => {
          pc.state = "stopped";
          pc.exitCode = 0;
          event(pc, Date.now() / 1000, "INFO", "training stopped, checkpoint saved (demo)");
        }, 2500);
        return { ok: true, id, message: "stopping: the training saves a checkpoint and exits" };
    }
  }

  private advance(pc: DemoPc, now: number, dtH: number): void {
    if (pc.state === "paused") pc.pausedH += dtH;
    if (pc.state !== "running") return;
    pc.activeH = Math.min(BUDGET_H, pc.activeH + dtH);
    while (pc.nextLogH <= pc.activeH) {
      logRollout(pc, now, pc.nextLogH);
      pc.nextLogH += LOG_EVERY_S / 3600;
    }
    while (pc.nextEvalH <= pc.activeH) {
      const r = evalReturn(decisionsAt(pc, pc.nextEvalH));
      logLine(pc, now, "INFO", "COMMANDER", `eval val-v2 return=${r.toFixed(3)} nearest=${DEMO_BASELINES.nearest.toFixed(3)}`);
      event(pc, now, "INFO", `validation: return ${r.toFixed(2)} (nearest ${DEMO_BASELINES.nearest.toFixed(2)})`);
      pc.nextEvalH += EVAL_EVERY_H;
    }
    if (!pc.warned && coverPct(pc) < 100) {
      pc.warned = true;
      event(pc, now, "WARNING", "at this speed the 72-h budget ends before the plan");
      logLine(pc, now, "WARNING", "COMMANDER", "health: the budget ends before the plan at the current speed");
    }
    if (pc.activeH >= BUDGET_H) {
      pc.state = "exited";
      pc.exitCode = 0;
      event(pc, now, "INFO", "72-h budget used: final checkpoint saved, training finished");
    }
  }

  private snapshot(now: number): Snapshot {
    return {
      version: 1,
      time: now,
      hub: { name: "demo", link_port: 8790, addresses: ["192.168.1.20"], started_at: this.started, commands: COMMANDS, offline_after_s: 20 },
      pcs: this.pcs.map((pc) => toPc(pc, now)),
    };
  }
}

function decisionsAt(pc: DemoPc, h: number): number {
  return Math.min(PLANNED, Math.round(h * 3600 * pc.speed));
}

function evalReturn(decisions: number): number {
  return -2.0 + 0.82 * (1 - Math.exp(-decisions / 6e6)); // a learning curve that levels off, demo only
}

function coverPct(pc: DemoPc): number {
  const done = decisionsAt(pc, pc.activeH);
  return Math.min(100, (100 * (done + pc.speed * (BUDGET_H - pc.activeH) * 3600)) / PLANNED);
}

function stages(done: number): { list: StageProgress[]; current: string; inStage: number; planned: number } {
  let before = 0;
  const list = STAGES.map(([name, planned]) => {
    const d = Math.max(0, Math.min(planned, done - before));
    before += planned;
    return { name, planned, done: d, finished: d >= planned };
  });
  const cur = list.find((s) => !s.finished) ?? list[list.length - 1];
  return { list, current: cur.name, inStage: cur.done, planned: cur.planned };
}

/** A smooth wobble in [-1, 1] so the machine numbers move without randomness. */
function wobble(t: number, phase: number): number {
  return Math.sin(t / 7 + phase) * 0.6 + Math.sin(t / 2.3 + phase * 2) * 0.4;
}

function toPc(pc: DemoPc, now: number): Pc {
  const done = decisionsAt(pc, pc.activeH);
  const st = stages(done);
  const training = pc.state === "running";
  const phase = pc.address.length + pc.speed;
  const left = Math.max(0, PLANNED - done);
  return {
    name: pc.name,
    address: pc.address,
    connected: true,
    connected_at: pc.startedAt,
    last_seen: now - 1,
    connection: "online",
    events: pc.events,
    replies: pc.replies,
    status: {
      name: pc.name,
      host: `${pc.name.toUpperCase()}-PC`,
      os: "Windows 11",
      state: pc.state,
      pid: pc.state === "stopped" || pc.state === "exited" ? null : 4200 + Math.round(pc.speed),
      exit_code: pc.exitCode,
      command: "train_commander.py --budget-hours 72",
      started_at: pc.startedAt,
      uptime_s: (pc.activeH + pc.pausedH) * 3600,
      paused_s: pc.pausedH * 3600,
      paused_since: pc.pausedSince,
      budget_paused: true,
      run: {
        dir: "experiments/demo_commander",
        budget_h: BUDGET_H,
        stages: st.list,
        stage: st.current,
        stage_decisions: st.inStage,
        stage_planned: st.planned,
        stage_eta_h: (st.planned - st.inStage) / pc.speed / 3600,
        decisions: done,
        planned: PLANNED,
        percent: (100 * done) / PLANNED,
        decisions_per_s: pc.speed,
        elapsed_h: pc.activeH,
        eta_h: left / pc.speed / 3600,
        deadline_h: BUDGET_H - pc.activeH,
        paused_h: pc.pausedH,
        last_time: clock(now),
        message: `rollout stage=${st.current}`,
        finished: pc.state === "exited",
        crashed: false,
        eval: { decisions: done, return_mean: evalReturn(done), burned_ha_mean: round1(38 - 14 * (1 - Math.exp(-done / 6e6))), escape_rate: 0.08, baselines: DEMO_BASELINES },
      },
      machine: {
        cpu_pct: Math.round(training ? 82 + 8 * wobble(now, phase) : 4 + wobble(now, phase)),
        ram_used_gb: round1(training ? 11.2 + 0.4 * wobble(now, phase + 1) : 6.1),
        ram_total_gb: 16,
        gpus: [{
          name: pc.gpu,
          util_pct: Math.round(training ? 64 + 12 * wobble(now, phase + 2) : 0),
          mem_used_mb: training ? 3900 : 600,
          mem_total_mb: 6144,
          temp_c: Math.round(training ? 71 + 3 * wobble(now, phase + 3) : 45),
        }],
      },
      allowed: COMMANDS,
      hubs: 1,
      time: now,
    },
  };
}

/** Rounded to one decimal, as SENTRY reports machine numbers. */
function round1(x: number): number {
  return Math.round(x * 10) / 10;
}

function event(pc: DemoPc, time: number, level: string, message: string): void {
  pc.events = [...pc.events, { time, level, message }].slice(-50);
}

function clock(t: number): string {
  const d = new Date(t * 1000);
  const p = (n: number) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}T${p(d.getHours())}:${p(d.getMinutes())}:${p(d.getSeconds())}`;
}

function logLine(pc: DemoPc, t: number, level: string, component: string, message: string): void {
  pc.log.push(`${clock(t)} | ${level.padEnd(5)} | ${component.padEnd(11)} | ${message}`);
  if (pc.log.length > 400) pc.log.splice(0, pc.log.length - 400);
}

function logRollout(pc: DemoPc, t: number, h: number): void {
  const done = decisionsAt(pc, h);
  logLine(pc, t, "INFO", "COMMANDER", `rollout stage=${stages(done).current} decisions=${done} speed=${pc.speed.toFixed(1)}/s elapsed=${h.toFixed(2)}h`);
}
