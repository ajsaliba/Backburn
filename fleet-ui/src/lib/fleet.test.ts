// `npm test` (tsx --test, like site/): the pure helpers decide what an admin sees and which buttons work.
import assert from "node:assert/strict";
import { test } from "node:test";
import { budgetView } from "./budget.ts";
import { ago, available, count, duration, evalVsNearest, feed, fleetProgress, hours, label, pausedFor, pct, replyTone, summary, tone } from "./fleet.ts";
import { addSnapshot, sparkPoints } from "./history.ts";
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
  assert.equal(label(pc()), "Training");
  assert.equal(tone(pc({}, { state: "paused" })), "warn");
  assert.equal(label(pc({ connection: "disconnected" })), "Disconnected");
  assert.equal(tone(pc({ connection: "offline" })), "bad");
  assert.equal(label(pc({}, { run: { crashed: true } })), "Crashed");
  assert.equal(label(pc({}, { state: "exited", exit_code: 0 })), "Finished");
  assert.equal(tone(pc({}, { state: "exited", exit_code: 3 })), "bad");
  assert.equal(label(pc({}, null)), "Connecting");
  assert.equal(label(pc({}, { state: "not_started" })), "Not started");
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
  assert.deepEqual(summary(snap), { total: 2, online: 2, running: 2, paused: 0, attention: 0 });
  assert.deepEqual(feed(null), []);
});

test("the budget strip leaves paused time out and warns when the plan does not fit (D229)", () => {
  const st = status({
    state: "paused", paused_s: 2 * 3600,
    run: { budget_h: 72, elapsed_h: 30, deadline_h: 42, planned: 19_440_000, decisions: 8_000_000, decisions_per_s: 60 },
  });
  const b = budgetView(st)!;
  assert.equal(b.activeH, 30);
  assert.equal(b.pausedH, 2);
  assert.equal(b.leftH, 42);
  assert.equal(Math.round(b.usedPct), 42);
  assert.equal(b.clockStopped, true);
  // 11.44 M decisions left at 60/s = 53 h > 42 h left: only part of the plan is reached
  assert.equal(Math.round(b.runLeftH!), 53);
  assert.equal(Math.round(b.coverPct!), 88);
  assert.equal(budgetView(status({ run: {} })), null, "no plan yet: nothing to draw");
  const fits = budgetView(status({ run: { budget_h: 72, elapsed_h: 70, deadline_h: 2, planned: 1000, decisions: 990, decisions_per_s: 75 } }))!;
  assert.equal(fits.coverPct, 100);
  assert.equal(fits.clockStopped, false);
});

test("history keeps one sample per new heartbeat, capped", () => {
  const snapAt = (t: number, dps: number): Snapshot => ({
    version: t, time: t, pcs: [pc({}, { time: t, run: { decisions_per_s: dps } })],
    hub: { name: "h", link_port: 8790, addresses: [], started_at: 0, commands: [], offline_after_s: 20 },
  });
  let h = addSnapshot({}, snapAt(10, 50));
  h = addSnapshot(h, snapAt(10, 99)); // same heartbeat pushed again (an event or a reply): no new sample
  assert.equal(h["pc-a"].length, 1);
  for (let t = 11; t < 20; t++) h = addSnapshot(h, snapAt(t, t), 5);
  assert.deepEqual(h["pc-a"].map((s) => s.speed), [15, 16, 17, 18, 19]);
  const same = addSnapshot(h, snapAt(19, 1));
  assert.equal(same, h, "unchanged history is the same object (no re-render)");
  assert.equal(sparkPoints([0, 50, 100], 100, 10, 100), "0.0,10.0 50.0,5.0 100.0,0.0");
  assert.equal(sparkPoints([5], 100, 10), "");
});

test("an evaluation is always shown next to the nearest rule", () => {
  assert.deepEqual(evalVsNearest({ return_mean: -0.5, baselines: { nearest: -0.45 } })?.delta?.toFixed(2), "-0.05");
  assert.equal(evalVsNearest({ return_mean: -0.5 })?.nearest, null);
  assert.equal(evalVsNearest(undefined), null);
});

test("the pause timer runs on the training PC's clock, not the admin's (D252)", () => {
  // The training PC's clock is 10 minutes behind the admin PC: paused_since and time are both in ITS clock.
  const p = pc({ last_seen: 2000 }, { state: "paused", paused_since: 1000 - 600, time: 1300 - 600 });
  assert.equal(pausedFor(p, 2004), 300 + 4, "300 s on the PC + 4 s since its report reached the hub");
  assert.equal(pausedFor(pc(), 2000), null, "not paused: no timer");
});

test("a command that was sent but not answered yet is not shown as a failure", () => {
  assert.equal(replyTone({ ok: true, id: "a", message: "pong" }), "ok");
  assert.equal(replyTone({ ok: false, id: "a", pending: true, message: "sent; pc-a has not answered yet" }), "pending");
  assert.equal(replyTone({ ok: false, id: null, message: "pc-a is not connected" }), "bad");
});

test("the heat line under the top bar is the fleet's mean progress", () => {
  const snap = (percents: (number | undefined)[]): Snapshot => ({
    version: 1, time: 0, pcs: percents.map((v, i) => pc({ name: `p${i}` }, { run: { percent: v } })),
    hub: { name: "h", link_port: 8790, addresses: [], started_at: 0, commands: [], offline_after_s: 20 },
  });
  assert.equal(fleetProgress(snap([20, 40, undefined])), 30, "PCs without a plan are left out");
  assert.equal(fleetProgress(snap([undefined])), null);
  assert.equal(fleetProgress(null), null);
});

// The website's demo fleet (D253): same shapes as the hub, and the budget stops while paused.
test("demo fleet: three PCs training, a pause stops the budget, stop ends the run", async () => {
  const { DemoFleet } = await import("./demo");
  const t0 = Date.now() / 1000; // the demo stamps commands with the real clock, so the test starts there too
  const fleet = new DemoFleet(t0);
  const first = fleet.tick(t0);
  assert.deepEqual(first.pcs.map((p) => p.name), ["chouf", "barouk", "qadisha"]);
  assert.equal(summary(first).running, 3);
  const used = (s: typeof first) => s.pcs[0].status!.run.elapsed_h!;
  const later = fleet.tick(t0 + 60); // 60 s = 60 training minutes
  assert.ok(Math.abs(used(later) - used(first) - 1) < 1e-9);

  const paused = await fleet.command("chouf", "pause");
  assert.equal(paused.ok, true);
  const t = t0 + 61;
  const a = fleet.tick(t);
  const b = fleet.tick(t + 60);
  assert.equal(used(b), used(a)); // paused: the budget does not move
  assert.equal(available(b.pcs[0]).resume, true);
  assert.ok(b.pcs[0].status!.run.paused_h! > 0);
  assert.equal((await fleet.command("chouf", "pause")).ok, false); // already paused

  assert.equal((await fleet.command("barouk", "stop")).ok, true);
  assert.equal(fleet.tick(t + 61).pcs[1].status!.state, "stopping");
  const log = await fleet.command("qadisha", "log");
  assert.ok((log.data?.lines ?? []).length > 0);
  // qadisha (52 decisions/s) cannot finish the 72-h plan: the warning is in its events.
  assert.ok(fleet.tick(t + 62).pcs[2].events.some((e) => e.message.includes("budget ends before the plan")));
});
