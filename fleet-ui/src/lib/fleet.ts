// Pure helpers of LOOKOUT (no browser, no React): tested by `npm test` (fleet.test.ts).
import type { Command, CommandResult, FleetEvent, Pc, Snapshot } from "./types";

/** 3725 → "1 h 02 min"; 42 → "42 s"; null → "—". */
export function duration(seconds: number | null | undefined): string {
  if (seconds == null || !Number.isFinite(seconds)) return "—";
  const s = Math.max(0, Math.round(seconds));
  if (s < 60) return `${s} s`;
  const m = Math.floor(s / 60);
  if (m < 60) return `${m} min`;
  const h = Math.floor(m / 60);
  if (h < 48) return `${h} h ${String(m % 60).padStart(2, "0")} min`;
  return `${Math.floor(h / 24)} d ${h % 24} h`;
}

/** Hours (as COMMANDER logs them) → the same text as `duration`. */
export function hours(h: number | null | undefined): string {
  return h == null ? "—" : duration(h * 3600);
}

/** How long ago a unix time was, against `now` (both seconds). */
export function ago(then: number | null | undefined, now: number): string {
  if (!then) return "never";
  const d = now - then;
  return d < 2 ? "just now" : `${duration(d)} ago`;
}

/** 19_440_000 → "19.4 M"; 124_000 → "124 k"; 3072 → "3,072". */
export function count(n: number | null | undefined): string {
  if (n == null) return "—";
  if (Math.abs(n) >= 1e6) return `${(n / 1e6).toFixed(1)} M`;
  if (Math.abs(n) >= 1e5) return `${Math.round(n / 1e3)} k`;
  return Math.round(n).toLocaleString("en-US");
}

/** Which commands make sense for this PC right now (and are allowed by it). */
export function available(pc: Pc): Record<Command, boolean> {
  const st = pc.status;
  const online = pc.connection === "online";
  const allowed = (c: Command) => online && !!st && st.allowed.includes(c);
  const state = st?.state;
  return {
    ping: allowed("ping"),
    status: allowed("status"),
    log: allowed("log"),
    pause: allowed("pause") && state === "running",
    resume: allowed("resume") && state === "paused",
    stop: allowed("stop") && (state === "running" || state === "paused"),
  };
}

export type Tone = "ok" | "warn" | "bad" | "idle";

/** The colour family for a PC: what an admin must notice first. */
export function tone(pc: Pc): Tone {
  if (pc.connection !== "online") return "bad";
  const st = pc.status;
  if (!st) return "idle";
  if (st.run.crashed || (st.state === "exited" && st.exit_code !== 0)) return "bad";
  if (st.state === "paused" || st.state === "stopping") return "warn";
  if (st.state === "running" || st.state === "watching") return "ok";
  return "idle";
}

/** One short phrase for the PC's state: connection problems win over the training state. */
export function label(pc: Pc): string {
  if (pc.connection === "disconnected") return "Disconnected";
  if (pc.connection === "offline") return "No heartbeat";
  const st = pc.status;
  if (!st) return "Connecting";
  if (st.run.crashed) return "Crashed";
  if (st.state === "exited") return st.exit_code === 0 ? "Finished" : `Exited with code ${st.exit_code}`;
  const text = { not_started: "Not started", running: "Training", paused: "Paused", stopping: "Stopping",
    stopped: "Stopped", watching: "Watching" } as const;  // prettier-ignore
  return text[st.state];
}

/** Every PC's events in one list, newest first, each tagged with its PC. */
export function feed(snap: Snapshot | null, limit = 60): (FleetEvent & { pc: string })[] {
  if (!snap) return [];
  return snap.pcs
    .flatMap((pc) => pc.events.map((e) => ({ ...e, pc: pc.name })))
    .sort((a, b) => b.time - a.time)
    .slice(0, limit);
}

/** Counts for the top bar. */
export function summary(snap: Snapshot | null): { total: number; online: number; running: number; paused: number; attention: number } {
  const pcs = snap?.pcs ?? [];
  const online = pcs.filter((p) => p.connection === "online");
  return {
    total: pcs.length,
    online: online.length,
    running: online.filter((p) => p.status?.state === "running").length,
    paused: online.filter((p) => p.status?.state === "paused").length,
    attention: pcs.filter((p) => tone(p) === "bad").length,
  };
}

/** A percentage clipped to [0, 100] for a bar width; null → 0. */
export function pct(value: number | null | undefined): number {
  return value == null || !Number.isFinite(value) ? 0 : Math.min(100, Math.max(0, value));
}

/** The model's last validation return next to the `nearest` rule: hard rule 2, never a result without its baseline.
 * Positive delta = the model does better than the rule (returns are negative costs, higher is better). */
export function evalVsNearest(e: { return_mean?: number; baselines?: Record<string, number> } | undefined):
  { model: number; nearest: number | null; delta: number | null } | null {
  if (!e || e.return_mean == null) return null;
  const nearest = e.baselines?.nearest ?? null;
  return { model: e.return_mean, nearest, delta: nearest == null ? null : e.return_mean - nearest };
}

/** How long the PC has been paused, in seconds, measured on the TRAINING PC's clock (its status time minus the time
 * the pause began) plus the time since that report reached the hub. Why not `Date.now() - paused_since`: the admin PC
 * and the training PC clocks can differ by minutes, and the difference would show up as pause time. */
export function pausedFor(pc: Pc, now: number): number | null {
  const st = pc.status;
  if (!st || st.state !== "paused" || st.paused_since == null) return null;
  return Math.max(0, st.time - st.paused_since) + Math.max(0, now - pc.last_seen);
}

export type ReplyTone = "ok" | "pending" | "bad";

/** How a command's answer is shown: done, sent but not answered yet (the PC may still act), or refused / failed. */
export function replyTone(r: CommandResult): ReplyTone {
  if (r.ok) return "ok";
  return r.pending ? "pending" : "bad";
}

/** The fleet's mean progress over the PCs that have a plan (0–100), or null: the heat line under the top bar. */
export function fleetProgress(snap: Snapshot | null): number | null {
  const known = (snap?.pcs ?? []).map((p) => p.status?.run.percent).filter((v): v is number => v != null);
  return known.length ? pct(known.reduce((a, b) => a + b, 0) / known.length) : null;
}
