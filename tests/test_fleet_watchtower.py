"""WATCHTOWER (D228) end to end on this machine: real SENTRYs dial real hubs over TCP, an admin pauses / resumes /
stops a training process through LOOKOUT's HTTP API, and foreign requests and wrong tokens are refused."""

from __future__ import annotations

import copy
import http.client
import json
import sys
import time

import pytest

from src.config import read_config_file
from src.fleet.sentry.agent import Sentry
from src.fleet.watchtower.hub import Watchtower

TOKEN = "fleet-test-token"
TICKER = [
    sys.executable,
    "-u",
    "-c",
    "import time\nwhile True:\n    print('tick', flush=True)\n    time.sleep(0.05)",
]


def _cfg():
    cfg = copy.deepcopy(read_config_file("fleet"))
    cfg["sentry"].update(heartbeat_s=0.1, reconnect_min_s=0.1, reconnect_max_s=0.2, stop_grace_s=5)
    cfg["ui"].update(push_min_interval_s=0.05, keepalive_s=0.5)
    cfg["hub"]["offline_after_s"] = 2.0
    return cfg


def _wait_for(predicate, timeout=10.0):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        value = predicate()
        if value:
            return value
        time.sleep(0.05)
    return None


@pytest.fixture
def make_hub(tmp_path):
    hubs = []

    def make(name="admin-test"):
        hub = Watchtower(TOKEN, name, _cfg(), link_host="127.0.0.1", link_port=0, ui_host="127.0.0.1", ui_port=0,
                         ui_dir=tmp_path / "ui", echo=False)  # fmt: skip
        hub.start()
        hubs.append(hub)
        return hub

    yield make
    for hub in hubs:
        hub.close()


@pytest.fixture
def make_sentry(tmp_path):
    sentries = []

    def make(hubs, name="pc-a", command=TICKER, token=TOKEN):
        addresses = [f"127.0.0.1:{h.link_address[1]}" for h in hubs]
        sentry = Sentry(addresses, name, command, token, _cfg(), root=tmp_path, echo=False)
        sentry.start()
        sentries.append(sentry)
        return sentry

    yield make
    for sentry in sentries:
        sentry.close()
        sentry._supervisor.kill()


def _pc(hub, name="pc-a"):
    return next((p for p in hub.snapshot()["pcs"] if p["name"] == name), None)


def _state(hub, name="pc-a"):
    pc = _pc(hub, name)
    return pc and pc["status"] and pc["status"]["state"]


def _request(hub, method, path, body=None, headers=None):
    conn = http.client.HTTPConnection(*hub.ui_address, timeout=10)
    data = json.dumps(body).encode() if body is not None else None
    base = {"Content-Type": "application/json", "X-Fleet-UI": "1"} if method == "POST" else {}
    conn.request(method, path, body=data, headers={**base, **(headers or {})})
    resp = conn.getresponse()
    raw = resp.read()
    conn.close()
    try:
        return resp.status, json.loads(raw)
    except json.JSONDecodeError:
        return resp.status, raw.decode()


def _command(hub, cmd, pc="pc-a", **kw):
    return _request(hub, "POST", f"/api/pcs/{pc}/command", {"cmd": cmd, "args": kw.pop("args", {})}, **kw)


def test_admin_pauses_resumes_and_stops_a_training_pc(make_hub, make_sentry):
    hub = make_hub()
    make_sentry([hub])
    assert _wait_for(lambda: _state(hub) == "running"), hub.snapshot()
    pc = _pc(hub)
    assert pc["connection"] == "online" and pc["address"] == "127.0.0.1"

    status, reply = _command(hub, "ping")
    assert status == 200 and reply["ok"] and reply["message"] == "pong"

    status, reply = _command(hub, "pause")
    assert status == 200 and reply["ok"], reply
    assert _wait_for(lambda: _state(hub) == "paused")

    status, reply = _command(hub, "pause")  # already paused: the PC refuses, the hub reports it
    assert status == 409 and not reply["ok"] and "cannot pause" in reply["message"]

    assert _command(hub, "resume")[1]["ok"]
    assert _wait_for(lambda: _state(hub) == "running")

    status, reply = _command(hub, "log", args={"lines": 5})
    assert reply["ok"] and 1 <= len(reply["data"]["lines"]) <= 5 and reply["data"]["lines"][-1] == "tick"

    assert _command(hub, "stop")[1]["ok"]
    assert _wait_for(lambda: _state(hub) == "stopped", timeout=15)
    replies = [r["cmd"] for r in _pc(hub)["replies"]]
    # `log` is a quiet read (LOOKOUT polls it every heartbeat): answered, but not kept in the history
    assert replies == ["ping", "pause", "pause", "resume", "stop"]
    assert all("data" not in r for r in _pc(hub)["replies"])  # log lines are not kept in the snapshot


def test_foreign_requests_are_refused(make_hub, make_sentry):
    hub = make_hub()
    make_sentry([hub])
    assert _wait_for(lambda: _state(hub) == "running")
    status, reply = _command(hub, "stop", headers={"X-Fleet-UI": ""})
    assert status == 403 and "X-Fleet-UI" in reply["message"]
    status, reply = _command(hub, "stop", headers={"Origin": "https://evil.example"})
    assert status == 403 and "cross-site" in reply["message"]
    status, reply = _command(hub, "stop", headers={"Host": "rebind.evil.example:8791"})
    assert status == 403 and "Host" in reply["message"]
    assert _command(hub, "format_disk")[1]["message"].startswith("unknown command")
    assert _command(hub, "ping", pc="nobody")[0] == 409
    assert _state(hub) == "running"  # none of them reached the PC


def test_wrong_token_pc_is_never_listed(make_hub, make_sentry):
    hub = make_hub()
    make_sentry([hub], name="intruder", token="not-the-token")
    make_sentry([hub], name="pc-a")
    assert _wait_for(lambda: _state(hub) == "running")
    time.sleep(0.3)
    assert [p["name"] for p in hub.snapshot()["pcs"]] == ["pc-a"]


def test_one_pc_reports_to_two_admin_hubs(make_hub, make_sentry):
    hub1, hub2 = make_hub("admin-1"), make_hub("admin-2")
    make_sentry([hub1, hub2])
    assert _wait_for(lambda: _state(hub1) == "running" and _state(hub2) == "running")
    assert _command(hub2, "pause")[1]["ok"]  # either admin can command it, both see the result
    assert _wait_for(lambda: _state(hub1) == "paused" and _state(hub2) == "paused")
    events = [e["message"] for e in _pc(hub1)["status"]["events"]]
    assert any(m.startswith("admin-2: pause") for m in events)


def test_disconnect_and_reconnect(make_hub, make_sentry):
    hub = make_hub()
    sentry = make_sentry([hub])
    assert _wait_for(lambda: _state(hub) == "running")
    with hub._lock:
        link = hub._links["pc-a"]
    link.close()  # the network drops
    assert _wait_for(lambda: _pc(hub)["connection"] == "disconnected" or len(_pc(hub)["events"]) >= 3)
    assert _wait_for(lambda: _pc(hub)["connection"] == "online" and hub._links.get("pc-a") is not link)
    assert sentry._supervisor.state == "running"  # the training never noticed
    messages = [e["message"] for e in _pc(hub)["events"]]
    assert messages[0].startswith("connected") and "disconnected" in messages


def test_silent_pc_turns_offline(make_hub):
    hub = make_hub()
    now = time.time()
    assert hub._connection({"connected": True, "last_seen": now - 1}, now) == "online"
    assert hub._connection({"connected": True, "last_seen": now - 60}, now) == "offline"
    assert hub._connection({"connected": False, "last_seen": now}, now) == "disconnected"


def test_event_stream_and_static_page(make_hub, make_sentry, tmp_path):
    hub = make_hub()
    (tmp_path / "ui").mkdir()
    (tmp_path / "ui" / "index.html").write_text("<h1>LOOKOUT</h1>", encoding="utf-8")
    (tmp_path / "secret.txt").write_text("secret", encoding="utf-8")
    assert _request(hub, "GET", "/")[1] == "<h1>LOOKOUT</h1>"
    assert _request(hub, "GET", "/pcs/pc-a")[1] == "<h1>LOOKOUT</h1>"  # page route → the app
    assert _request(hub, "GET", "/../secret.txt")[1] == "<h1>LOOKOUT</h1>"  # never outside the folder
    assert _request(hub, "GET", "/api/health")[1] == {"ok": True, "hub": "admin-test"}

    conn = http.client.HTTPConnection(*hub.ui_address, timeout=10)
    conn.request("GET", "/api/events")
    resp = conn.getresponse()
    assert resp.getheader("Content-Type") == "text/event-stream"
    assert resp.fp.readline() == b"event: state\n"
    first = json.loads(resp.fp.readline().removeprefix(b"data: "))
    assert first["hub"]["name"] == "admin-test" and first["pcs"] == []
    make_sentry([hub])
    names = []
    for _ in range(50):  # later pushes show the PC that connected
        line = resp.fp.readline()
        if line.startswith(b"data: "):
            names = [p["name"] for p in json.loads(line.removeprefix(b"data: "))["pcs"]]
            if names:
                break
    conn.close()
    assert names == ["pc-a"]


def _free_port():
    import socket

    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def test_command_lines_as_separate_processes(tmp_path):
    """What the launchers run (deploy/fleet/watchtower.*, deploy/training/sentry.*): two processes, token from the
    environment, the hub's LOOKOUT API pauses the training started by SENTRY's command line."""
    import os
    import subprocess

    from src.config import ROOT

    link, ui = _free_port(), _free_port()
    env = {**os.environ, "WILDFIRE_FLEET_TOKEN": TOKEN, "PYTHONUTF8": "1"}
    hub = subprocess.Popen([sys.executable, "-m", "src.fleet.watchtower", "--name", "cli-hub", "--port", str(link),
                            "--ui-port", str(ui)], cwd=ROOT, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)  # fmt: skip
    sentry = subprocess.Popen([sys.executable, "-m", "src.fleet.sentry", "--hub", f"127.0.0.1:{link}", "--name", "cli-pc",
                               "--", *TICKER], cwd=ROOT, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)  # fmt: skip
    fake_hub = type("H", (), {"ui_address": ("127.0.0.1", ui)})()
    try:

        def cli_state():
            try:
                pcs = _request(fake_hub, "GET", "/api/state")[1]["pcs"]
            except (OSError, TypeError, KeyError):
                return None
            return pcs and pcs[0]["status"] and pcs[0]["status"]["state"]

        assert _wait_for(lambda: cli_state() == "running", timeout=30), "hub never saw the SENTRY process"
        status, reply = _command(fake_hub, "pause", pc="cli-pc")
        assert status == 200 and reply["ok"], reply
        assert _wait_for(lambda: cli_state() == "paused", timeout=10)
        assert _command(fake_hub, "stop", pc="cli-pc")[1]["ok"]  # the training child has its own process group:
        assert _wait_for(lambda: cli_state() == "stopped", timeout=15)  # killing SENTRY alone would orphan it
    finally:
        for proc in (sentry, hub):
            proc.kill()
            proc.wait(10)
