"""WATCHTOWER (D228): the hub on an admin PC. Accepts the training PCs, keeps their status, forwards commands.

    python -m src.fleet.watchtower --new-token     once: create the shared token (.fleet-token), copy it to each PC
    python -m src.fleet.watchtower                 run the hub; open http://127.0.0.1:8791 (LOOKOUT)

Two doors, two audiences:
- the LINK door (TCP `link.port` 8790 on every network card): training PCs dial it by this PC's IP address and must
  pass the SIGNAL handshake. Open it in the firewall once (docs/how-fleet-works.md).
- the UI door (HTTP `ui.port` 8791 on 127.0.0.1 only): LOOKOUT in this PC's browser. It can stop training, so by
  default nobody else on the LAN reaches it (`_http.py`).

Threads: one accepts connections; one per connected PC reads its messages; one HTTP server (one thread per request);
one ticker notices PCs that went silent. All share `self._pcs` under one lock; every change bumps `self._version`
and wakes the LOOKOUT streams (Server-Sent Events), which send one snapshot per change (at most `ui.push_min_interval_s`
apart). A snapshot of 10 PCs is ~15 KB, so even a busy fleet is a trickle.

Several admin PCs: each runs its own WATCHTOWER; a training PC started with several --hub addresses reports to all.
"""

from __future__ import annotations

import argparse
import collections
import secrets
import socket
import threading
import time
import uuid
from pathlib import Path
from typing import Any

from src.config import ROOT, read_config_file
from src.fleet.signal import COMMANDS, HandshakeError, Link, read_token, server_handshake
from src.fleet.watchtower._http import _serve_ui

# Read-only commands LOOKOUT sends by itself (the log tab asks for `log` every heartbeat): their replies go back to the
# page that asked, but are not echoed in the hub's terminal, not kept in the PC's reply history (they would push the
# admin's real pause / resume / stop replies out of it within minutes) and do not wake the event streams.
_QUIET = ("log", "status")


class Watchtower:
    """The hub. `start()` opens both doors in background threads; `close()` shuts them."""

    def __init__(
        self,
        token: str,
        name: str | None = None,
        cfg: dict | None = None,
        link_host: str | None = None,
        link_port: int | None = None,
        ui_host: str | None = None,
        ui_port: int | None = None,
        ui_dir: Path | None = None,
        echo: bool = True,
    ):
        self.cfg = cfg or read_config_file("fleet")
        self.name = name or socket.gethostname()
        self._token = token
        self._echo = echo
        link, ui = self.cfg["link"], self.cfg["ui"]
        self.link_address = (link_host or link["bind"], int(link["port"] if link_port is None else link_port))
        self.ui_address = (ui_host or ui["host"], int(ui["port"] if ui_port is None else ui_port))
        self.ui_dir = ui_dir or ROOT / ui["static_dir"]
        self._history = int(self.cfg["hub"]["history"])
        self._offline_after = float(self.cfg["hub"]["offline_after_s"])
        self._pcs: dict[str, dict] = {}
        self._links: dict[str, Link] = {}
        self._waiting: dict[str, tuple[threading.Event, dict]] = {}
        self._lock = threading.Lock()
        self._changed = threading.Condition(self._lock)
        self._version = 0
        self._started_at = time.time()
        self._addresses = (
            _lan_addresses()
        )  # looked up once: getaddrinfo may ask DNS, too slow for every snapshot
        self._closing = threading.Event()
        self._listener: socket.socket | None = None
        self._ui_server = None

    # ---- life cycle -----------------------------------------------------------------------------------------------
    def start(self) -> None:
        """Open the link door and the UI door. Port 0 = any free port (tests); the real ports are then in
        link_address / ui_address."""
        listener = socket.create_server(self.link_address, reuse_port=False)
        listener.settimeout(0.5)
        self._listener = listener
        self.link_address = (self.link_address[0], listener.getsockname()[1])
        self._ui_server = _serve_ui(self)
        self.ui_address = (self.ui_address[0], self._ui_server.server_address[1])
        threading.Thread(target=self._accept_loop, name="watchtower-accept", daemon=True).start()
        threading.Thread(target=self._ui_server.serve_forever, name="watchtower-ui", daemon=True).start()
        threading.Thread(target=self._tick_loop, name="watchtower-tick", daemon=True).start()

    def close(self) -> None:
        self._closing.set()
        if self._ui_server is not None:
            self._ui_server.shutdown()
            self._ui_server.server_close()
        if self._listener is not None:
            self._listener.close()
        with self._lock:
            links = list(self._links.values())
            self._changed.notify_all()
        for link in links:
            link.close()

    # ---- what LOOKOUT reads and does ------------------------------------------------------------------------------
    def snapshot(self) -> dict[str, Any]:
        """The hub and every PC it has seen, as one JSON-ready dict."""
        with self._lock:
            return self._snapshot_locked()

    def _snapshot_locked(self) -> dict[str, Any]:
        now = time.time()
        pcs = []
        for pc in self._pcs.values():
            view = {k: v for k, v in pc.items() if k not in ("events", "replies")}
            view["connection"] = self._connection(pc, now)
            view["events"] = list(pc["events"])
            view["replies"] = list(pc["replies"])
            pcs.append(view)
        pcs.sort(key=lambda p: p["name"].lower())
        hub = {
            "name": self.name,
            "link_port": self.link_address[1],
            "addresses": self._addresses,
            "started_at": self._started_at,
            "commands": list(COMMANDS),
            "offline_after_s": self._offline_after,
        }
        return {"version": self._version, "time": now, "hub": hub, "pcs": pcs}

    def send_command(
        self, pc: str, cmd: str, args: dict | None = None, by: str | None = None, wait_s: float = 5.0
    ) -> dict[str, Any]:
        """Send one command to a PC and wait up to wait_s for its reply.

        Returns {ok, id, message, data?, pending?}: ok False with a reason if the PC is unknown / not connected or the
        command is not one of COMMANDS; pending True if the PC did not answer in time (it may still act)."""
        if cmd not in COMMANDS:
            return {"ok": False, "id": None, "message": f"unknown command {cmd!r}"}
        cid = uuid.uuid4().hex[:12]
        done, slot = threading.Event(), {}
        with self._lock:
            link = self._links.get(pc)
            if link is None or link.closed:
                return {"ok": False, "id": None, "message": f"{pc} is not connected"}
            self._waiting[cid] = (done, slot)
        try:
            link.send({"kind": "command", "id": cid, "cmd": cmd, "args": args or {}, "by": by or self.name})
        except OSError as err:
            with self._lock:
                self._waiting.pop(cid, None)
            return {"ok": False, "id": cid, "message": f"sending to {pc} failed: {err}"}
        if cmd not in _QUIET:
            self._say(f"→ {pc}: {cmd}")
        if not done.wait(wait_s):
            with self._lock:
                self._waiting.pop(cid, None)
            return {"ok": False, "id": cid, "pending": True, "message": f"sent; {pc} has not answered yet"}
        return {"id": cid, **slot}

    def _wait_change(self, version: int, timeout: float) -> int:
        """Block until the version differs from `version` (or timeout / closing); return the current version."""
        with self._changed:
            if self._version == version and not self._closing.is_set():
                self._changed.wait(timeout)
            return self._version

    # ---- the link door --------------------------------------------------------------------------------------------
    def _accept_loop(self) -> None:
        while not self._closing.is_set():
            try:
                sock, _addr = self._listener.accept()
            except TimeoutError:
                continue
            except OSError:
                return
            threading.Thread(target=self._serve_pc, args=(sock,), name="watchtower-pc", daemon=True).start()

    def _serve_pc(self, sock: socket.socket) -> None:
        """Handshake with one training PC, then read its messages until it disconnects."""
        link_cfg = self.cfg["link"]
        sock.settimeout(float(link_cfg["handshake_timeout_s"]))
        try:
            link, hello = server_handshake(sock, self._token, self.name, int(link_cfg["max_frame_bytes"]))
        except (HandshakeError, OSError) as err:
            self._say(f"refused a connection: {err}")
            sock.close()
            return
        sock.settimeout(None)
        name = str(hello["name"])
        self._register(name, link)
        try:
            link.send({"kind": "welcome", "hub": self.name})
            while True:
                body = link.recv()
                if body is None:
                    break
                self._on_message(name, body)
        except (HandshakeError, OSError) as err:
            self._say(f"{name}: connection dropped ({err})")
        finally:
            link.close()
            self._unregister(name, link)

    def _register(self, name: str, link: Link) -> None:
        now = time.time()
        with self._lock:
            old = self._links.get(name)
            pc = self._pcs.setdefault(
                name,
                {
                    "name": name,
                    "status": None,
                    "events": collections.deque(maxlen=self._history),
                    "replies": collections.deque(maxlen=self._history),
                },
            )
            pc.update(address=link.peer, connected=True, connected_at=now, last_seen=now)
            self._links[name] = link
            self._add_event(
                pc,
                "INFO",
                f"connected from {link.peer}" + (" (replaces the previous connection)" if old else ""),
            )
        if old is not None:
            old.close()
        self._say(f"{name} connected from {link.peer}")

    def _unregister(self, name: str, link: Link) -> None:
        with self._lock:
            if self._links.get(name) is not link:  # already replaced by a newer connection of the same PC
                return
            del self._links[name]
            pc = self._pcs[name]
            pc["connected"] = False
            self._add_event(pc, "WARNING", "disconnected")
        self._say(f"{name} disconnected")

    def _on_message(self, name: str, body: dict) -> None:
        kind = body.get("kind")
        with self._lock:
            pc = self._pcs[name]
            pc["last_seen"] = time.time()
            if kind == "status" and isinstance(body.get("status"), dict):
                pc["status"] = body["status"]
            elif kind == "event":
                self._add_event(
                    pc, str(body.get("level", "INFO")), str(body.get("message", "")), body.get("time")
                )
            elif kind == "reply":
                waiter = self._waiting.pop(str(body.get("id")), None)
                if waiter is not None:
                    waiter[1].update(
                        ok=bool(body.get("ok")), message=body.get("message"), data=body.get("data") or {}
                    )
                    waiter[0].set()
                if body.get("cmd") in _QUIET:
                    return  # answered; nothing on the page changes (see _QUIET)
                reply = {k: body.get(k) for k in ("id", "cmd", "ok", "message")}
                reply["time"] = time.time()
                pc["replies"].append(reply)  # without `data` (log lines): the snapshot stays small
            self._bump()

    def _add_event(self, pc: dict, level: str, message: str, when: float | None = None) -> None:
        """Caller holds the lock."""
        pc["events"].append({"time": when or time.time(), "level": level, "message": message})
        self._bump()

    def _bump(self) -> None:
        """Caller holds the lock: something changed, wake the LOOKOUT streams."""
        self._version += 1
        self._changed.notify_all()

    # ---- silence detection ----------------------------------------------------------------------------------------
    def _connection(self, pc: dict, now: float) -> str:
        if not pc.get("connected"):
            return "disconnected"
        return "online" if now - pc["last_seen"] <= self._offline_after else "offline"

    def _tick_loop(self) -> None:
        """Once a second: a PC that went silent changes its shown connection, so the page must be told."""
        seen: dict[str, str] = {}
        while not self._closing.wait(1.0):
            with self._lock:
                now = time.time()
                current = {name: self._connection(pc, now) for name, pc in self._pcs.items()}
                if current != seen:
                    seen = current
                    self._bump()

    def _say(self, message: str) -> None:
        if self._echo:
            print(f"[WATCHTOWER {time.strftime('%H:%M:%S')}] {message}", flush=True)


def _lan_addresses() -> list[str]:
    """This PC's IPv4 addresses that training PCs can type (loopback left out)."""
    ips: set[str] = set()
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            ips.add(str(info[4][0]))
    except OSError:
        pass
    try:  # the address of the card that holds the default route; a UDP "connect" sends no packet
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
            probe.connect(("10.255.255.255", 1))
            ips.add(probe.getsockname()[0])
    except OSError:
        pass
    return sorted(ip for ip in ips if not ip.startswith("127."))


def _new_token(path: Path, force: bool) -> int:
    if path.exists() and not force:
        print(f"{path} already exists (use --force to replace it; every PC then needs the new token)")
        return 1
    token = secrets.token_urlsafe(32)
    path.write_text(token + "\n", encoding="utf-8")
    print(f"New fleet token written to {path}:\n\n    {token}\n")
    print(
        "Copy this file (or the token) into the package folder of every training PC and every other admin PC."
    )
    return 0


def main(argv: list[str] | None = None) -> int:
    """Command line of WATCHTOWER (see the module docstring)."""
    cfg = read_config_file("fleet")
    parser = argparse.ArgumentParser(
        prog="python -m src.fleet.watchtower", description=__doc__.split("\n\n")[0]
    )
    parser.add_argument("--name", help="how training PCs and logs name this hub (default: hostname)")
    parser.add_argument(
        "--port", type=int, help=f"link port for training PCs (default {cfg['link']['port']})"
    )
    parser.add_argument("--ui-port", type=int, help=f"LOOKOUT port (default {cfg['ui']['port']})")
    parser.add_argument("--ui-host", help="LOOKOUT address (default 127.0.0.1: this PC only)")
    parser.add_argument(
        "--token", help="fleet token (default: WILDFIRE_FLEET_TOKEN or the .fleet-token file)"
    )
    parser.add_argument("--new-token", action="store_true", help="create a new token file and exit")
    parser.add_argument("--force", action="store_true", help="with --new-token: replace an existing token")
    args = parser.parse_args(argv)
    token_path = ROOT / cfg["token"]["file"]
    if args.new_token:
        return _new_token(token_path, args.force)
    try:
        token = read_token(args.token, cfg["token"], ROOT)
    except HandshakeError as err:
        print(f"[WATCHTOWER] {err}")
        return 2
    hub = Watchtower(token, args.name, cfg, link_port=args.port, ui_host=args.ui_host, ui_port=args.ui_port)
    hub.start()
    ips = _lan_addresses() or ["<this PC's IP>"]
    print(f"[WATCHTOWER] hub '{hub.name}' is up")
    print(f"  LOOKOUT (this PC):   http://{hub.ui_address[0]}:{hub.ui_address[1]}")
    print(f"  training PCs dial:   {' or '.join(f'{ip}:{hub.link_address[1]}' for ip in ips)}")
    print(f"     e.g.  sentry.cmd -Hub {ips[0]} -Seed 0")
    if not hub.ui_dir.joinpath("index.html").exists():
        print(
            f"  (LOOKOUT is not built yet: cd fleet-ui && npm ci && npm run build; until then {hub.ui_dir} is empty)"
        )
    print("  Ctrl+C closes the hub (the training PCs keep training and reconnect when it is back)")
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        hub.close()
    return 0
