"""Message transport to the C++ simulator: framing + two ways to reach it.

Message = [uint32 LE header length][uint32 LE payload length][header: UTF-8 JSON][payload: raw bytes]
(the same framing as unreal/.../Core/WfProtocol.h).

- HeadlessTransport: starts unreal/core_build/build/wf_core_server(.exe) and talks over its stdin/stdout.
  No Unreal needed — this is what the tests and headless training use.
- TcpTransport: connects to the Unreal game/editor running AWildfireSimActor in Bridge mode (port 7777).
"""

from __future__ import annotations

import json
import socket
import struct
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BUILD_DIR = ROOT / "unreal" / "core_build" / "build"


def encode(header: dict, payload: bytes = b"") -> bytes:
    """Frame one message."""
    head = json.dumps(header, separators=(",", ":")).encode("utf-8")
    return struct.pack("<II", len(head), len(payload)) + head + payload


def core_server_path() -> Path:
    """Path of the built headless server (see scripts/build_ue_core.py)."""
    for name in ("wf_core_server.exe", "wf_core_server"):
        path = BUILD_DIR / name
        if path.exists():
            return path
    raise FileNotFoundError(
        f"wf_core_server not built in {BUILD_DIR}; run `uv run python scripts/build_ue_core.py`"
    )


class _Transport:
    """Request/reply over a byte stream."""

    def _send(self, data: bytes) -> None:
        raise NotImplementedError

    def _recv_exact(self, n: int) -> bytes:
        raise NotImplementedError

    def request(self, header: dict, payload: bytes = b"") -> tuple[dict, bytes]:
        self._send(encode(header, payload))
        h_len, p_len = struct.unpack("<II", self._recv_exact(8))
        reply = json.loads(self._recv_exact(h_len).decode("utf-8"))
        body = self._recv_exact(p_len) if p_len else b""
        if not reply.get("ok", False):
            raise RuntimeError(f"simulator error on {header.get('cmd')!r}: {reply.get('error')}")
        return reply, body

    def close(self) -> None:
        raise NotImplementedError


class HeadlessTransport(_Transport):
    """The C++ core (`wf_core_server`) as a child process."""

    def __init__(self, exe: Path | str | None = None):
        self.proc = subprocess.Popen(
            [str(exe or core_server_path())], stdin=subprocess.PIPE, stdout=subprocess.PIPE, bufsize=0
        )

    def _send(self, data: bytes) -> None:
        self.proc.stdin.write(data)
        self.proc.stdin.flush()

    def _recv_exact(self, n: int) -> bytes:
        chunks, got = [], 0
        while got < n:
            chunk = self.proc.stdout.read(n - got)
            if not chunk:
                raise ConnectionError("wf_core_server closed its output (crashed?)")
            chunks.append(chunk)
            got += len(chunk)
        return b"".join(chunks)

    def close(self) -> None:
        if self.proc.poll() is None:
            try:
                self.request({"cmd": "close"})
            except (OSError, ConnectionError, RuntimeError):
                pass
            self.proc.wait(timeout=5)


class TcpTransport(_Transport):
    """The Unreal game/editor (AWildfireSimActor, Mode = Bridge) listening on host:port."""

    def __init__(self, host: str = "127.0.0.1", port: int = 7777, timeout_s: float = 60.0):
        self.sock = socket.create_connection((host, port), timeout=timeout_s)
        self.sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)

    def _send(self, data: bytes) -> None:
        self.sock.sendall(data)

    def _recv_exact(self, n: int) -> bytes:
        buf = bytearray()
        while len(buf) < n:
            chunk = self.sock.recv(min(n - len(buf), 1 << 20))
            if not chunk:
                raise ConnectionError("Unreal closed the connection")
            buf += chunk
        return bytes(buf)

    def close(self) -> None:
        try:
            self.sock.close()
        except OSError:
            pass
