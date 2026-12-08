// The shapes WATCHTOWER sends (src/fleet/watchtower/hub.py `snapshot`, src/fleet/sentry/agent.py `status`, D228).
// Optional fields are missing until the first heartbeat / the first record of a run, or from an older SENTRY.

export type Connection = "online" | "offline" | "disconnected";
export type TrainingState = "not_started" | "running" | "paused" | "stopping" | "stopped" | "exited" | "watching";
export type Command = "ping" | "status" | "pause" | "resume" | "stop" | "log";

export interface FleetEvent {
  time: number; // unix seconds
  level: string; // INFO | WARNING | ERROR | CRITICAL
  message: string;
}

export interface Reply {
  id: string | null;
  cmd: Command;
  ok: boolean;
  message: string;
  time: number;
}

export interface Gpu {
  name: string;
  util_pct: number | null;
  mem_used_mb: number | null;
  mem_total_mb: number | null;
  temp_c: number | null;
}

export interface StageProgress {
  name: string;
  planned: number;
  done: number;
  finished: boolean;
}

export interface EvalSummary {
  decisions?: number;
  return_mean?: number;
  burned_ha_mean?: number;
  escape_rate?: number;
  baselines?: Record<string, number>;
}

export interface RunSummary {
  dir?: string;
  budget_h?: number; // the run's budget (configs/training.yaml budget.hours), from the plan record
  stages?: StageProgress[];
  stage?: string;
  stage_decisions?: number; // done IN the current stage (SENTRY derives it from the run-wide counter, D252)
  stage_planned?: number;
  stage_eta_h?: number | null; // time the rest of the current stage needs at the current speed (D252)
  decisions?: number; // done in the whole run
  planned?: number; // the whole plan
  percent?: number | null;
  decisions_per_s?: number;
  elapsed_h?: number; // ACTIVE hours: COMMANDER leaves paused time out (D229)
  eta_h?: number | null; // time the rest of the PLAN needs (COMMANDER's own estimate); null = unknown
  deadline_h?: number | null; // budget left; null when the run has no stop at the budget
  paused_h?: number;
  last_time?: string;
  message?: string;
  finished?: boolean;
  crashed?: boolean;
  eval?: EvalSummary;
}

export interface PcStatus {
  name: string;
  host: string;
  os: string;
  state: TrainingState;
  pid: number | null;
  exit_code: number | null;
  command: string | null;
  started_at: number | null;
  uptime_s: number | null;
  paused_s: number;
  paused_since?: number | null;
  budget_paused?: boolean; // SENTRY has told the run's budget clock about the pauses (D229)
  run: RunSummary;
  machine: { cpu_pct: number | null; ram_used_gb: number | null; ram_total_gb: number | null; gpus: Gpu[] };
  allowed: Command[];
  hubs: number;
  time: number;
}

export interface Pc {
  name: string;
  address: string;
  connected: boolean;
  connected_at: number;
  last_seen: number;
  connection: Connection;
  status: PcStatus | null;
  events: FleetEvent[];
  replies: Reply[];
}

export interface Snapshot {
  version: number;
  time: number;
  hub: { name: string; link_port: number; addresses: string[]; started_at: number; commands: Command[]; offline_after_s: number };
  pcs: Pc[];
}

export interface CommandResult {
  ok: boolean;
  id: string | null;
  message: string;
  pending?: boolean;
  data?: { lines?: string[] };
}
