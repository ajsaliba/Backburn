"""SENTRY (D228): the agent on a training PC. Runs the training as its child and keeps the admins informed.

    python -m src.fleet.sentry --hub 192.168.1.20 -- powershell -File deploy/training/train.ps1 -Seed 0
    python -m src.fleet.sentry --hub 192.168.1.20 --hub 192.168.1.21 --name chouf -- ...   two admin PCs
    python -m src.fleet.sentry --hub 192.168.1.20 --watch            report a run started without SENTRY (no control)

(deploy/training/sentry.cmd and sentry.sh type this for you.)

What it does, every `sentry.heartbeat_s` (configs/fleet.yaml):
1. reads the new lines of the run's logs/train.jsonl (where the training is, `_progress.py`);
2. samples CPU / RAM / GPU (`_machine.py`);
3. sends one status message to every connected hub (SIGNAL, sealed).
And whenever a hub sends a command, it executes it (`_process.py`), prints it in this terminal so the person at the
training PC sees what an admin did, and replies.

Connections: SENTRY dials every hub (training PC → admin PC by IP), so nothing on the training PC listens on the
network. A lost hub is retried after 1, 2, 4 ... up to 30 s; the training never waits for a hub.
Ctrl+C in this terminal stops the training too (as Ctrl+C in train.cmd did before), then closes SENTRY.
"""

from __future__ import annotations

import argparse
import collections
import json
import os
import platform
import socket
import sys
import threading
import time
from pathlib import Path
from typing import Any

from src.config import ROOT, read_config_file
from src.fleet.sentry._machine import _Machine
from src.fleet.sentry._process import _Supervisor
from src.fleet.sentry._progress import _RunWatcher
from src.fleet.signal import COMMANDS, PROTOCOL_VERSION, HandshakeError, Link, client_handshake, read_token


class Sentry:
    """One training PC's agent. `start()` runs it in background threads; `run()` blocks until Ctrl+C."""

    def __init__(
        self,
        hubs: list[str],
        name: str,
        command: list[str] | None,
        token: str,
        cfg: dict | None = None,
        root: Path = ROOT,
        echo: bool = True,
    ):
        self.cfg = cfg or read_config_file("fleet")
        s = self.cfg["sentry"]
        self.name = name
        self.hubs = [_parse_hub(h, int(self.cfg["link"]["port"])) for h in hubs]
        self.command = command
        self._token = token
        self._echo = echo
        self._allowed = [c for c in s["allowed_commands"] if c in COMMANDS]
        self._supervisor = _Supervisor(command, root, int(s["log_buffer_lines"]), echo=echo)
        self._supervisor._on_exit = self._on_training_exit
        self._watcher = _RunWatcher(root / s["runs_dir"], since=time.time() if command else 0.0)
        self._watch_lock = threading.Lock()  # the heartbeat and a command may both read the run's log
        # D229: pause = pause the 72-hour budget. The file name is COMMANDER's setting (configs/training.yaml, ALMANAC).
        self._pause_file = str(read_config_file("training")["budget"]["pause_file"])
        self._ledger_dirty = False  # paused time not yet written (the run folder did not exist yet)
        self._ledger_path: Path | None = None
        self._machine = _Machine(float(s["machine_every_s"]), float(s["gpu_every_s"]))
        self._links: dict[str, Link] = {}
        self._events: collections.deque[dict] = collections.deque(maxlen=20)
        self._lock = threading.Lock()
        self._closing = threading.Event()
        self._host, self._os = socket.gethostname(), platform.platform(terse=True)

    # ---- life cycle -----------------------------------------------------------------------------------------------
    def start(self) -> None:
        """Start the training (unless watching) and the background threads; returns at once."""
        self._supervisor.start()
        for host, port in self.hubs:
            threading.Thread(
                target=self._hub_loop, args=(host, port), name=f"sentry-hub-{host}", daemon=True
            ).start()
        threading.Thread(target=self._heartbeat_loop, name="sentry-heartbeat", daemon=True).start()

    def run(self) -> int:
        """Start, then wait until Ctrl+C (which also stops the training). Returns the training's exit code."""
        self.start()
        self._say(f"SENTRY '{self.name}' reporting to {', '.join(f'{h}:{p}' for h, p in self.hubs)}")
        try:
            while not self._closing.wait(0.5):
                pass
        except KeyboardInterrupt:
            self._say("Ctrl+C: stopping the training and closing SENTRY")
            self.close(stop_training=True)
        code = self._supervisor.exit_code
        return 0 if code is None else code

    def close(self, stop_training: bool = False) -> None:
        """Disconnect from every hub; with stop_training, stop the child first (graceful, then killed)."""
        if stop_training and self._supervisor.state in ("running", "paused"):
            self._supervisor.stop(float(self.cfg["sentry"]["stop_grace_s"]))
            if self._supervisor.proc is not None:
                try:
                    self._supervisor.proc.wait(float(self.cfg["sentry"]["stop_grace_s"]) + 5)
                except Exception:  # noqa: BLE001 - still alive after the grace period: kill it
                    self._supervisor.kill()
        self._closing.set()
        with self._lock:
            links = list(self._links.values())
            self._links.clear()
        for link in links:
            link.close()

    # ---- status and commands --------------------------------------------------------------------------------------
    def status(self) -> dict[str, Any]:
        """Everything the admins see about this PC (one heartbeat)."""
        sup = self._supervisor
        now = time.time()
        uptime = (sup.ended_at or now) - sup.started_at if sup.started_at else None
        with self._lock:
            hubs = len(self._links)
        return {
            "name": self.name,
            "host": self._host,
            "os": self._os,
            "protocol": PROTOCOL_VERSION,
            "state": sup.state,
            "pid": sup.proc.pid if sup.proc else None,
            "exit_code": sup.exit_code,
            "command": " ".join(self.command) if self.command else None,
            "started_at": sup.started_at,
            "uptime_s": round(uptime, 1) if uptime is not None else None,
            "paused_s": round(sup.paused_seconds(), 1),
            "paused_since": sup.paused_since,
            "budget_paused": self._ledger_path is not None,  # the run's budget clock knows about the pauses
            "run": dict(self._watcher.summary),
            "machine": self._machine.sample(),
            "allowed": self._allowed,
            "hubs": hubs,
            "events": list(self._events),
            "time": now,
        }

    def handle(self, cmd: str, args: dict | None = None, by: str = "admin") -> dict[str, Any]:
        """Execute one admin command; returns the reply body {ok, message, data}."""
        args = args or {}
        if cmd not in COMMANDS:
            ok, message, data = False, f"unknown command {cmd!r}", {}
        elif cmd not in self._allowed:
            ok, message, data = (
                False,
                f"this PC does not accept '{cmd}' (configs/fleet.yaml sentry.allowed_commands)",
                {},
            )
        elif cmd == "ping":
            ok, message, data = True, "pong", {"time": time.time()}
        elif cmd == "status":
            ok, message, data = True, "status", {"status": self.status()}
        elif cmd == "log":
            ok, message, data = self._log(args)
        elif self.command is None:
            ok, message, data = (
                False,
                "this SENTRY only watches a run (--watch): it cannot pause or stop it",
                {},
            )
        elif cmd == "pause":
            (ok, message), data = self._supervisor.pause(), {}
            if ok:
                message += self._write_ledger()
        elif cmd == "resume":
            # Write the total BEFORE waking the processes: the training then reads it first thing (D229).
            note = self._write_ledger() if self._supervisor.state == "paused" else ""
            if note.endswith("paused too"):  # written: the pause just ended is left out of the budget
                note = "; the pause is left out of the 72-h budget"
            (ok, message), data = self._supervisor.resume(), {}
            if ok:
                message += note
                self._write_ledger()  # "paused": false
        else:  # stop
            if self._supervisor.state == "paused":
                self._write_ledger()
            (ok, message), data = self._supervisor.stop(float(self.cfg["sentry"]["stop_grace_s"])), {}
        if cmd not in ("ping", "status", "log"):
            self._say(f"{by}: {cmd} → {message}")
            self._event("INFO" if ok else "WARNING", f"{by}: {cmd} → {message}")
        return {"ok": ok, "message": message, "data": data}

    def _log(self, args: dict) -> tuple[bool, str, dict]:
        limit = int(self.cfg["sentry"]["log_reply_lines"])
        try:
            n = max(1, min(int(args.get("lines", limit)), limit))
        except (TypeError, ValueError):
            n = limit
        lines = self._supervisor.tail(n)
        if not lines and self._watcher.run_dir is not None:  # watch mode: the run's own text log
            lines = _tail_file(self._watcher.run_dir / "logs" / "train.log", n)
        return True, f"last {len(lines)} lines", {"lines": lines}

    # ---- background threads ---------------------------------------------------------------------------------------
    def _hub_loop(self, host: str, port: int) -> None:
        """Keep one hub connected: dial, handshake, then execute its commands until the connection drops."""
        link_cfg, s = self.cfg["link"], self.cfg["sentry"]
        wait, key, last_error = float(s["reconnect_min_s"]), f"{host}:{port}", None
        while not self._closing.is_set():
            link = None
            try:
                sock = socket.create_connection((host, port), timeout=float(link_cfg["handshake_timeout_s"]))
                link, welcome = client_handshake(
                    sock, self._token, self.name, int(link_cfg["max_frame_bytes"])
                )
                sock.settimeout(None)
                with self._lock:
                    self._links[key] = link
                self._say(f"connected to hub '{welcome.get('hub', '?')}' at {key}")
                wait, last_error = float(s["reconnect_min_s"]), None
                self._send(link, {"kind": "status", "status": self.status()})
                self._serve(link)
                if not self._closing.is_set():
                    self._say(f"hub {key} disconnected; retrying")
            except HandshakeError as err:
                if str(err) != last_error:
                    self._say(f"hub {key} refused: {err}")
                last_error = str(err)
            except OSError as err:
                if str(err) != last_error:
                    self._say(f"hub {key} not reachable ({err}); retrying every ≤ {s['reconnect_max_s']} s")
                last_error = str(err)
            finally:
                with self._lock:
                    if self._links.get(key) is link:
                        self._links.pop(key, None)
                if link is not None:
                    link.close()
            self._closing.wait(wait)
            wait = min(wait * 2, float(s["reconnect_max_s"]))

    def _serve(self, link: Link) -> None:
        """Commands from one hub, until it disconnects."""
        while not self._closing.is_set():
            try:
                body = link.recv()
            except (HandshakeError, OSError):
                return
            if body is None:
                return
            if body.get("kind") != "command":
                continue
            reply = self.handle(str(body.get("cmd")), body.get("args") or {}, str(body.get("by") or "admin"))
            self._send(link, {"kind": "reply", "id": body.get("id"), "cmd": body.get("cmd"), **reply})
            if body.get("cmd") not in ("ping", "log", "status"):
                self._broadcast({"kind": "status", "status": self.status()})  # show the new state at once

    def _heartbeat_loop(self) -> None:
        """Every heartbeat: read the run's progress, tell the hubs about new events, send the status."""
        every = float(self.cfg["sentry"]["heartbeat_s"])
        while not self._closing.is_set():
            with self._watch_lock:
                events = self._watcher.poll()
            for event in events:
                self._event(event["level"], event["message"])
            if self._ledger_dirty:  # a pause happened before the run folder existed
                self._write_ledger()
            self._broadcast({"kind": "status", "status": self.status()})
            self._closing.wait(every)

    def _write_ledger(self) -> str:
        """Write the total paused time into the run folder's pause file (D229); returns a note for the reply.

        Atomic (temporary file + rename), so COMMANDER never reads a half-written file."""
        sup = self._supervisor
        with self._watch_lock:
            self._watcher.poll()
            run_dir = self._watcher.run_dir
        if run_dir is None:
            self._ledger_dirty = True
            return "; budget clock: run folder not found yet, written as soon as it exists"
        record = {
            "paused_s": round(sup.paused_seconds(), 3),
            "paused": sup.state == "paused",
            "since": sup.paused_since,
            "updated": time.time(),
            "writer": f"SENTRY {self.name}",
        }
        path = run_dir / self._pause_file
        tmp = path.with_suffix(".tmp")
        try:
            tmp.write_text(json.dumps(record), encoding="utf-8")
            _replace_with_retry(tmp, path)
        except OSError as err:
            self._ledger_dirty = True  # the heartbeat tries again every few seconds
            return f"; budget clock NOT updated yet ({err})"
        self._ledger_dirty, self._ledger_path = False, path
        return "; the 72-h budget clock is paused too" if record["paused"] else ""

    def _on_training_exit(self, state: str, code: int) -> None:
        with self._watch_lock:
            self._watcher.poll()
        message = f"training {state} (exit code {code})"
        self._say(message + "; SENTRY keeps reporting until you close it (Ctrl+C)")
        self._event("INFO" if code == 0 else "WARNING", message)
        self._broadcast({"kind": "status", "status": self.status()})

    def _event(self, level: str, message: str) -> None:
        event = {"time": time.time(), "level": level, "message": message}
        self._events.append(event)
        self._broadcast({"kind": "event", **event})

    def _broadcast(self, body: dict) -> None:
        with self._lock:
            links = list(self._links.values())
        for link in links:
            self._send(link, body)

    @staticmethod
    def _send(link: Link, body: dict) -> None:
        try:
            link.send(body)
        except OSError:
            link.close()  # its hub loop sees the closed connection and reconnects

    def _say(self, message: str) -> None:
        if self._echo:
            print(f"[SENTRY {time.strftime('%H:%M:%S')}] {message}", flush=True)


def _replace_with_retry(src: Path, dst: Path, tries: int = 50, wait_s: float = 0.02) -> None:
    """os.replace, retried for up to ~1 s. Why: on Windows a file cannot be replaced while another process has it
    open, and COMMANDER opens the pause file for a moment every few seconds to read it (a "sharing violation")."""
    for attempt in range(tries):
        try:
            os.replace(src, dst)
            return
        except PermissionError:
            if attempt == tries - 1:
                raise
            time.sleep(wait_s)


def _parse_hub(text: str, default_port: int) -> tuple[str, int]:
    """'192.168.1.20' → (ip, default port); '192.168.1.20:9000' → (ip, 9000); '[fe80::1]:9000' for IPv6."""
    text = text.strip()
    if text.startswith("["):
        host, _, rest = text[1:].partition("]")
        return host, int(rest[1:]) if rest.startswith(":") else default_port
    if text.count(":") == 1:
        host, port = text.split(":")
        return host, int(port)
    return text, default_port


def _tail_file(path: Path, n: int) -> list[str]:
    """Last n lines of a text file, reading only its end (a 72-hour log is large)."""
    try:
        with open(path, "rb") as fh:
            fh.seek(0, 2)
            size = fh.tell()
            fh.seek(max(0, size - 200 * n))
            text = fh.read().decode("utf-8", errors="replace")
    except OSError:
        return []
    return text.splitlines()[-n:]


def main(argv: list[str] | None = None) -> int:
    """Command line of SENTRY (see the module docstring)."""
    parser = argparse.ArgumentParser(prog="python -m src.fleet.sentry", description=__doc__.split("\n\n")[0])
    parser.add_argument(
        "--hub", action="append", required=True, help="admin PC as IP[:port]; repeat for several"
    )
    parser.add_argument(
        "--name", default=socket.gethostname(), help="how the admins see this PC (default: hostname)"
    )
    parser.add_argument(
        "--token", help="fleet token (default: WILDFIRE_FLEET_TOKEN or the .fleet-token file)"
    )
    parser.add_argument("--watch", action="store_true", help="only report the newest run; start nothing")
    parser.add_argument("command", nargs=argparse.REMAINDER, help="-- the training command to run")
    args = parser.parse_args(argv)
    command = [c for c in args.command if c != "--"] or None
    if command is None and not args.watch:
        parser.error("give the training command after --, or --watch to only report")
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")
    cfg = read_config_file("fleet")
    try:
        token = read_token(args.token, cfg["token"], ROOT)
    except HandshakeError as err:
        print(f"[SENTRY] {err}", file=sys.stderr)
        return 2
    return Sentry(args.hub, args.name, None if args.watch else command, token, cfg).run()
