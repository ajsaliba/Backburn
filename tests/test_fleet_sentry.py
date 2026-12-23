"""SENTRY (D228): pause / resume / stop act on the whole process tree, progress is read from train.jsonl, and
commands outside the allowed list are refused."""

from __future__ import annotations

import copy
import json
import sys
import textwrap
import time

import pytest

from src.config import read_config_file
from src.fleet.sentry._machine import _Machine
from src.fleet.sentry._process import _Supervisor
from src.fleet.sentry._progress import _RunWatcher
from src.fleet.sentry.agent import Sentry, _parse_hub, _tail_file


def _cfg(**sentry):
    cfg = copy.deepcopy(read_config_file("fleet"))
    cfg["sentry"].update(heartbeat_s=0.1, stop_grace_s=5, **sentry)
    return cfg


def _ticker(tmp_path):
    """A child that starts a grandchild; both append a tick to their own file every 20 ms (like train → workers)."""
    script = tmp_path / "ticker.py"
    script.write_text(
        textwrap.dedent(
            """
            import subprocess, sys, time
            from pathlib import Path
            out = Path(sys.argv[1])
            if len(sys.argv) < 3:
                subprocess.Popen([sys.executable, __file__, str(out.with_suffix(".child")), "child"])
            print("started", flush=True)
            while True:
                with open(out, "a") as fh:
                    fh.write("x")
                time.sleep(0.02)
            """
        ),
        encoding="utf-8",
    )
    return [sys.executable, str(script), str(tmp_path / "ticks.parent")]


def _size(path):
    return path.stat().st_size if path.exists() else 0


def _wait_for(predicate, timeout=10.0):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if predicate():
            return True
        time.sleep(0.05)
    return False


def test_pause_resume_stop_whole_tree(tmp_path):
    sup = _Supervisor(_ticker(tmp_path), tmp_path, buffer_lines=50, echo=False)
    sup.start()
    parent, child = tmp_path / "ticks.parent", tmp_path / "ticks.child"
    try:
        assert _wait_for(lambda: _size(parent) > 5 and _size(child) > 5), "ticker did not start"
        ok, msg = sup.pause()
        assert ok and sup.state == "paused", msg
        time.sleep(0.3)  # let any write already in flight land
        p0, c0 = _size(parent), _size(child)
        time.sleep(0.5)
        assert (_size(parent), _size(child)) == (p0, c0), "a process of the tree kept running while paused"
        assert sup.pause()[0] is False  # already paused
        ok, msg = sup.resume()
        assert ok and sup.state == "running", msg
        assert _wait_for(lambda: _size(parent) > p0 and _size(child) > c0), "the tree did not resume"
        assert sup.paused_seconds() >= 0.5
        ok, msg = sup.stop(grace_s=5)
        assert ok and "stopping" in msg
        assert _wait_for(lambda: sup.state == "stopped", timeout=15), sup.state
        assert sup.resume()[0] is False
        assert "started" in sup.tail(50)  # on Linux the interrupt adds a traceback after it
    finally:
        sup.kill()
    c1 = _size(child)
    time.sleep(0.5)
    assert _size(child) == c1, "the grandchild survived the stop"


def test_stop_while_paused(tmp_path):
    sup = _Supervisor(_ticker(tmp_path), tmp_path, buffer_lines=50, echo=False)
    sup.start()
    try:
        assert _wait_for(lambda: _size(tmp_path / "ticks.parent") > 5)
        assert sup.pause()[0]
        assert sup.stop(grace_s=5)[0]
        assert _wait_for(lambda: sup.state == "stopped", timeout=15), sup.state
    finally:
        sup.kill()


def test_process_that_ends_by_itself_is_exited(tmp_path):
    sup = _Supervisor([sys.executable, "-c", "print('done')"], tmp_path, buffer_lines=10, echo=False)
    seen = []
    sup._on_exit = lambda state, code: seen.append((state, code))
    sup.start()
    assert _wait_for(lambda: sup.state == "exited")
    assert sup.exit_code == 0 and sup.tail(5) == ["done"] and seen == [("exited", 0)]


def _record(fh, **rec):
    fh.write(json.dumps({"time": "2026-11-25T10:00:00", "level": "INFO", **rec}) + "\n")


def test_run_watcher_follows_train_jsonl(tmp_path):
    # Records as COMMANDER writes them (src/agents/_runlog.py): a rollout's `decisions` is the model's step counter,
    # which keeps counting across stages, and `planned` is the whole plan; stage_end counts the decisions IN the stage.
    run = tmp_path / "20261125-1000_commander"
    (run / "logs").mkdir(parents=True)
    log = run / "logs" / "train.jsonl"
    with open(log, "w", encoding="utf-8") as fh:
        _record(fh, component="ALMANAC", event="plan", stages={"calm": 1000, "windy": 3000}, hours=72)
        _record(fh, component="COMMANDER", event="rollout", stage="calm", decisions=500, planned=4000,
                decisions_per_s=80.0, elapsed_h=0.1, eta_h=0.2, deadline_h=71.9, message="rollout 1")  # fmt: skip
    watcher = _RunWatcher(tmp_path, since=0.0)
    assert watcher.poll() == []
    s = watcher.summary
    assert s["dir"] == run.name and s["stage"] == "calm" and s["decisions"] == 500 and s["planned"] == 4000
    assert s["budget_h"] == 72 and s["stage_decisions"] == 500 and s["stage_planned"] == 1000
    assert abs(s["stage_eta_h"] - 500 / 80 / 3600) < 1e-3  # this stage's time left, not the whole plan's
    with open(log, "a", encoding="utf-8") as fh:
        _record(fh, component="COMMANDER", event="stage_end", name="calm", decisions=1000)
        _record(fh, component="COMMANDER", event="rollout", stage="windy", decisions=1600, planned=4000)
        _record(fh, level="WARNING", component="COMMANDER", event="health", message="entropy collapsed")
        fh.write('{"time": "2026-11-25T10:05:00", "event": "rol')  # a line the trainer is still writing
    events = watcher.poll()
    # 1000 (calm, finished) + 600 (windy) = 1600, NOT 1000 + 1600: the run-wide counter is not added twice
    assert s["decisions"] == 1600 and s["percent"] == 40.0 and s["stage"] == "windy"
    assert s["stage_decisions"] == 600 and s["stage_planned"] == 3000
    assert [(x["name"], x["done"], x["finished"]) for x in s["stages"]] == [
        ("calm", 1000, True),
        ("windy", 600, False),
    ]
    assert events == [{"level": "WARNING", "message": "COMMANDER: entropy collapsed"}]
    with open(log, "a", encoding="utf-8") as fh:
        fh.write('lout", "component": "COMMANDER", "stage": "windy", "decisions": 1900, "planned": 4000}\n')
        _record(
            fh, level="CRITICAL", component="COMMANDER", event="crash", message="training stopped by an error"
        )
    events = watcher.poll()
    assert s["decisions"] == 1900 and s["crashed"] is True
    assert events == [{"level": "CRITICAL", "message": "training stopped by an error"}]


def test_run_watcher_drops_infinite_numbers(tmp_path):
    # budget.stop_at_hours off → COMMANDER logs deadline_h = inf, written by json as Infinity. A browser cannot parse
    # that, so SENTRY must never pass it on: unknown numbers become None.
    run = tmp_path / "20261125-1000_commander"
    (run / "logs").mkdir(parents=True)
    with open(run / "logs" / "train.jsonl", "w", encoding="utf-8") as fh:
        _record(fh, component="ALMANAC", event="plan", stages={"calm": 1000}, hours=72)
        _record(fh, component="COMMANDER", event="rollout", stage="calm", decisions=10, planned=1000,
                decisions_per_s=0.0, elapsed_h=0.1, eta_h=float("inf"), deadline_h=float("inf"))  # fmt: skip
    watcher = _RunWatcher(tmp_path, since=0.0)
    watcher.poll()
    s = watcher.summary
    assert s["deadline_h"] is None and s["eta_h"] is None and s["stage_eta_h"] is None
    json.dumps(s, allow_nan=False)  # what the hub sends to the browser: strict JSON


def test_run_watcher_ignores_runs_older_than_the_start(tmp_path):
    (tmp_path / "20200101-0000_old" / "logs").mkdir(parents=True)
    (tmp_path / "20200101-0000_old" / "logs" / "train.jsonl").write_text("", encoding="utf-8")
    watcher = _RunWatcher(tmp_path, since=time.time() + 3600)
    watcher.poll()
    assert watcher.run_dir is None


def test_commands_refused_outside_the_allowed_list(tmp_path):
    sentry = Sentry(["127.0.0.1:1"], "pc", None, "t", _cfg(allowed_commands=["ping", "status", "log"]),
                    root=tmp_path, echo=False)  # fmt: skip
    assert sentry.handle("ping")["ok"]
    assert sentry.handle("format_disk")["message"].startswith("unknown command")
    refused = sentry.handle("stop")
    assert not refused["ok"] and "does not accept" in refused["message"]
    status = sentry.handle("status")["data"]["status"]
    assert status["state"] == "watching" and status["allowed"] == ["ping", "status", "log"]


def test_watch_mode_cannot_control(tmp_path):
    sentry = Sentry(["127.0.0.1:1"], "pc", None, "t", _cfg(), root=tmp_path, echo=False)
    reply = sentry.handle("pause")
    assert not reply["ok"] and "only watches" in reply["message"]


def test_parse_hub_and_tail_file(tmp_path):
    assert _parse_hub("192.168.1.20", 8790) == ("192.168.1.20", 8790)
    assert _parse_hub("10.0.0.5:9000", 8790) == ("10.0.0.5", 9000)
    assert _parse_hub("[fe80::1]:9001", 8790) == ("fe80::1", 9001)
    assert _parse_hub("[::1]", 8790) == ("::1", 8790)
    log = tmp_path / "train.log"
    log.write_text("\n".join(f"line {i}" for i in range(1000)), encoding="utf-8")
    assert _tail_file(log, 3) == ["line 997", "line 998", "line 999"]


def test_machine_sample_shape():
    machine = _Machine(machine_every_s=0.0, gpu_every_s=1e9)
    machine.sample()
    time.sleep(0.1)
    s = machine.sample()
    assert set(s) == {"cpu_pct", "ram_used_gb", "ram_total_gb", "gpus"}
    if sys.platform in ("win32", "linux"):
        assert s["ram_total_gb"] > 0 and 0.0 <= s["cpu_pct"] <= 100.0


@pytest.mark.parametrize("lines", ["5", "abc", 10_000])
def test_log_command_is_bounded(tmp_path, lines):
    sentry = Sentry(["127.0.0.1:1"], "pc", [sys.executable, "-c", "print(1)"], "t", _cfg(log_reply_lines=7),
                    root=tmp_path, echo=False)  # fmt: skip
    sentry._supervisor.lines.extend(str(i) for i in range(100))
    got = sentry.handle("log", {"lines": lines})["data"]["lines"]
    assert len(got) == (5 if lines == "5" else 7)


def _clocked_trainer(tmp_path):
    """A child that behaves like COMMANDER for the budget: makes a run folder, attaches COMMANDER's own run clock
    (src/agents/_clock.py) to the pause file, and keeps writing its active seconds and the wall seconds."""
    from src.config import ROOT, read_config_file

    pause_file = read_config_file("training")["budget"]["pause_file"]
    script = tmp_path / "clocked.py"
    lines = [
        "import json, sys, time",
        "from pathlib import Path",
        f"sys.path.insert(0, {str(ROOT)!r})",
        "from src.agents._clock import _RunClock",
        "clock = _RunClock(recheck_s=0.05)",
        f"base = Path({str(tmp_path)!r})",
        "run = base / 'experiments' / (time.strftime('%Y%m%d-%H%M') + '_commander')",
        "(run / 'logs').mkdir(parents=True, exist_ok=True)",
        "(run / 'logs' / 'train.jsonl').write_text(json.dumps({'event': 'run'}) + chr(10))",
        f"clock.attach(run / {pause_file!r})",
        "start = time.monotonic()",
        "print('started', flush=True)",
        "while True:",
        "    reading = {'active': clock.active_s(fresh=True), 'wall': time.monotonic() - start}",
        "    (base / 'clock.json').write_text(json.dumps(reading))",
        "    time.sleep(0.02)",
    ]
    script.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return [sys.executable, str(script)]


def test_pause_also_pauses_the_training_budget_clock(tmp_path):
    """D229 end to end: SENTRY pauses a process that runs COMMANDER's clock; after resume, its active time is the wall
    time minus the pause, so the 72-hour budget lost nothing."""
    sentry = Sentry(["127.0.0.1:1"], "pc", _clocked_trainer(tmp_path), "t", _cfg(), root=tmp_path, echo=False)
    sentry._supervisor.start()
    reading = tmp_path / "clock.json"

    def clock():
        try:
            return json.loads(reading.read_text())
        except (OSError, ValueError):
            return None

    try:
        assert _wait_for(lambda: (c := clock()) and c["wall"] > 0.5), "clocked trainer did not start"
        reply = sentry.handle("pause")
        assert reply["ok"] and "budget clock is paused too" in reply["message"], reply
        ledger = next((tmp_path / "experiments").glob("*/pause_ledger.json"))
        assert json.loads(ledger.read_text())["paused"] is True
        time.sleep(1.5)
        resumed = sentry.handle("resume")
        assert resumed["ok"] and "left out of the 72-h budget" in resumed["message"], resumed
        # Keep the reading the wait accepted: the child rewrites clock.json every 20 ms, so a second read can catch
        # the file half-written and get None.
        final = {}
        assert _wait_for(lambda: (c := clock()) and c["wall"] > 3.0 and not final.update(c), timeout=15)
        lost = final["wall"] - final["active"]
        assert 1.3 <= lost <= 2.2, f"budget clock lost {lost:.2f} s for a 1.5 s pause"
        record = json.loads(ledger.read_text())
        assert record["paused"] is False and record["paused_s"] >= 1.5
        assert sentry.status()["budget_paused"] is True
    finally:
        sentry._supervisor.kill()
