// `npm test` (tsx --test, like site/): the pure helpers decide what an admin sees and which buttons work.
import assert from "node:assert/strict";
import { test } from "node:test";
import { ago, available, count, duration, feed, hours, label, pct, summary, tone } from "./fleet.ts";
import type { Pc, PcStatus, Snapshot } from "./types.ts";

function status(over: Partial<PcStatus> = {}): PcStatus {
  return {
    name: "pc-a", host: "pc-a", os: "Windows-11", state: "running", pid: 42, exit_code: null, command: "train",
    started_at: 0, uptime_s: 10, paused_s: 0, run: {}, hubs: 1, time: 0,
    machine: { cpu_pct: 50, ram_used_gb: 8, ram_total_gb: 16, gpus: [] },
    allowed: ["ping", "status", "pause", "resume", "stop", "log"],
    ...over,
  };
}

function pc(over: Partial<Pc> = {}, st: Partial<PcStatus> | null = {}): Pc {
  return {
    name: "pc-a", address: "192.168.1.31", connected: true, connected_at: 0, last_seen: 0, connection: "online",
    status: st === null ? null : status(st), events: [], replies: [], ...over,
  };
}

test("durations read like a person would say them", () => {
  assert.equal(duration(42), "42 s");
  assert.equal(duration(600), "10 min");
  assert.equal(duration(3725), "1 h 02 min");
  assert.equal(duration(72 * 3600), "3 d 0 h");
  assert.equal(duration(null), "—");
  assert.equal(hours(1.5), "1 h 30 min");
  assert.equal(ago(100, 101), "just now");
  assert.equal(ago(100, 400), "5 min ago");
  assert.equal(ago(0, 400), "never");
});

test("counts", () => {
  assert.equal(count(3072), "3,072");
  assert.equal(count(19_440_000), "19.4 M");
  assert.equal(count(124_000), "124 k");
  assert.equal(count(undefined), "—");
  assert.equal(pct(140), 100);
  assert.equal(pct(null), 0);
});

test("only the commands that make sense are enabled", () => {
  assert.deepEqual(available(pc()), { ping: true, status: true, log: true, pause: true, resume: false, stop: true });
  const paused = available(pc({}, { state: "paused" }));
  assert.equal(paused.pause, false);
  assert.equal(paused.resume, true);
  assert.equal(paused.stop, true);
  const finished = available(pc({}, { state: "exited", exit_code: 0 }));
  assert.equal(finished.stop, false);
  assert.equal(finished.log, true);
  const offline = available(pc({ connection: "offline" }));
  assert.ok(Object.values(offline).every((v) => v === false), "nothing can be sent to a silent PC");
  const noStop = available(pc({}, { allowed: ["ping", "status", "log"] }));
  assert.equal(noStop.stop, false, "a PC that forbids remote stops gets no stop button");
});

test("the badge shows the most important problem first", () => {
  assert.equal(tone(pc()), "ok");
  assert.equal(label(pc()), "running");
  assert.equal(tone(pc({}, { state: "paused" })), "warn");
  assert.equal(label(pc({ connection: "disconnected" })), "disconnected");
  assert.equal(tone(pc({ connection: "offline" })), "bad");
  assert.equal(label(pc({}, { run: { crashed: true } })), "crashed");
  assert.equal(label(pc({}, { state: "exited", exit_code: 0 })), "finished");
  assert.equal(tone(pc({}, { state: "exited", exit_code: 3 })), "bad");
  assert.equal(label(pc({}, null)), "connecting");
  assert.equal(label(pc({}, { state: "not_started" })), "not started");
});

test("feed merges every PC's events, newest first", () => {
  const snap: Snapshot = {
    version: 1, time: 0, pcs: [
      pc({ name: "a", events: [{ time: 1, level: "INFO", message: "a1" }, { time: 5, level: "INFO", message: "a5" }] }),
      pc({ name: "b", events: [{ time: 3, level: "WARNING", message: "b3" }] }),
    ],
    hub: { name: "h", link_port: 8790, addresses: [], started_at: 0, commands: [], offline_after_s: 20 },
  };
  assert.deepEqual(feed(snap).map((e) => `${e.pc}:${e.message}`), ["a:a5", "b:b3", "a:a1"]);
  assert.deepEqual(feed(snap, 1).length, 1);
  assert.deepEqual(summary(snap), { total: 2, online: 2, running: 2, attention: 0 });
  assert.deepEqual(feed(null), []);
});
