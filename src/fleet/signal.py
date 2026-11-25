"""SIGNAL (D228): the protocol between SENTRY (training PC) and WATCHTOWER (admin PC).

Transport: one TCP connection, one JSON object per line (UTF-8, compact, so a line never holds a raw newline).
Easy to read in a packet capture and to explain; no library needed on either side.

Handshake (both sides prove they know the shared token; the token itself never crosses the network):

    SENTRY                                                   WATCHTOWER
    hello     {proto, role, name, nonce_s}            ─────►
              ◄───── challenge {proto, name, nonce_h, proof_h = HMAC(token, "hub|" + nonce_s + nonce_h)}
    checks proof_h (is it really our hub?)
    auth      {proof_s = HMAC(token, "sentry|" + nonce_h + nonce_s)}  ─────►
                                                             checks proof_s (is it really one of our PCs?)
              ◄───── welcome (the first sealed message)

Why each piece:
- Fresh random nonces from BOTH sides: a recorded handshake cannot be replayed, each side picks half of the challenge.
- Different labels ("hub|", "sentry|") and nonce order: a proof cannot be reflected back to its sender.
- `hmac.compare_digest`: comparing in constant time, so timing does not leak how many characters matched.

After the handshake every message is SEALED: {"seq": n, "body": {...}, "mac": HMAC(key, direction|seq|body)} with a
session key derived from both nonces. The receiver drops the connection on a wrong MAC or a seq that is not exactly
one more than the last: an injected, altered, reordered or replayed message (e.g. a fake "stop") is refused.
Not encrypted: status and log lines are readable on the LAN (fine for training numbers; see docs/how-fleet-works.md).

Bodies (the "kind" field):
    SENTRY → hub   status {status}                    every heartbeat (configs/fleet.yaml sentry.heartbeat_s)
                   reply  {id, ok, message, data}     answer to one command
                   event  {level, message}            something happened (training finished, crashed, ...)
    hub → SENTRY   welcome {hub}                      first message after the handshake
                   command {id, cmd, args, by}        cmd is one of COMMANDS
"""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import secrets
import socket
import threading
from pathlib import Path
from typing import Any

PROTOCOL_VERSION = 1
# Every command an admin may send. A SENTRY may accept fewer (configs/fleet.yaml sentry.allowed_commands).
COMMANDS = ("ping", "status", "pause", "resume", "stop", "log")
_NONCE_BYTES = 16
_DEFAULT_MAX_FRAME = 1 << 20


class HandshakeError(Exception):
    """The other side is not a peer of this fleet (wrong token, wrong protocol, or it broke off)."""


def read_token(explicit: str | None, cfg: dict[str, Any], root: Path) -> str:
    """The shared secret: `explicit` (a --token argument), else the environment variable, else the token file.

    Raises HandshakeError when none is set, because running without a secret would let anyone command the PCs."""
    if explicit:
        return explicit.strip()
    from_env = os.environ.get(cfg["env"], "").strip()
    if from_env:
        return from_env
    path = root / cfg["file"]
    if path.exists():
        token = path.read_text(encoding="utf-8").strip()
        if token:
            return token
    raise HandshakeError(
        f"no fleet token: set {cfg['env']}, pass --token, or put the token in {path} "
        "(create one on the admin PC with: python -m src.fleet.watchtower --new-token)"
    )


def _proof(token: str, label: str, first: str, second: str) -> str:
    """HMAC-SHA256 of label|first|second under the token, as hex."""
    msg = f"{label}|{first}|{second}".encode()
    return hmac.new(token.encode(), msg, hashlib.sha256).hexdigest()


class Link:
    """A connection after a successful handshake: sends and receives sealed, numbered messages.

    `send` may be called from several threads (a lock keeps lines whole and seq in order); `recv` from one."""

    def __init__(self, sock: socket.socket, reader, key: bytes, outgoing: str, incoming: str, max_frame: int):
        self.sock = sock
        self.peer = _peer_ip(sock)
        self._key, self._out_label, self._in_label = key, outgoing, incoming
        self._reader = reader  # the handshake's buffered reader, kept so no byte it already read is lost
        self._max = max_frame
        self._send_lock = threading.Lock()
        self._out_seq = 0
        self._in_seq = 0
        self.closed = False

    def _mac(self, label: str, seq: int, body_text: str) -> str:
        return hmac.new(self._key, f"{label}|{seq}|{body_text}".encode(), hashlib.sha256).hexdigest()

    def send(self, body: dict[str, Any]) -> None:
        """Seal and send one message. Raises OSError if the connection is gone."""
        body_text = json.dumps(body, separators=(",", ":"), sort_keys=True)
        with self._send_lock:
            self._out_seq += 1
            frame = {
                "seq": self._out_seq,
                "body": body_text,
                "mac": self._mac(self._out_label, self._out_seq, body_text),
            }
            _write_line(self.sock, frame)

    def recv(self) -> dict[str, Any] | None:
        """The next message body, or None when the peer closed the connection.

        Raises HandshakeError on a message that is not correctly sealed (the caller drops the connection)."""
        frame = _read_line(self._reader, self._max)
        if frame is None:
            return None
        try:
            seq, body_text, mac = int(frame["seq"]), str(frame["body"]), str(frame["mac"])
        except (KeyError, TypeError, ValueError) as err:
            raise HandshakeError(f"malformed message from {self.peer}") from err
        if seq != self._in_seq + 1:
            raise HandshakeError(f"message {seq} from {self.peer} out of order (expected {self._in_seq + 1})")
        if not hmac.compare_digest(mac, self._mac(self._in_label, seq, body_text)):
            raise HandshakeError(f"message {seq} from {self.peer} has a wrong signature")
        self._in_seq = seq
        body = json.loads(body_text)
        if not isinstance(body, dict):
            raise HandshakeError(f"message {seq} from {self.peer} is not an object")
        return body

    def close(self) -> None:
        """Close the connection (safe to call twice)."""
        self.closed = True
        for closer in (lambda: self.sock.shutdown(socket.SHUT_RDWR), self._reader.close, self.sock.close):
            try:
                closer()
            except OSError:
                pass


def client_handshake(
    sock: socket.socket, token: str, name: str, max_frame: int = _DEFAULT_MAX_FRAME
) -> tuple[Link, dict[str, Any]]:
    """SENTRY's side of the handshake on a connected socket. Returns the Link and the hub's welcome body.

    On any failure the socket is closed before the error is raised (see `_closing_on_error`)."""
    return _closing_on_error(sock, lambda reader: _client_steps(sock, reader, token, name, max_frame))


def _client_steps(sock, reader, token: str, name: str, max_frame: int) -> tuple[Link, dict[str, Any]]:
    nonce_s = secrets.token_hex(_NONCE_BYTES)
    _write_line(
        sock, {"type": "hello", "proto": PROTOCOL_VERSION, "role": "sentry", "name": name, "nonce": nonce_s}
    )
    challenge = _expect(reader, "challenge", max_frame)
    nonce_h = str(challenge.get("nonce", ""))
    if challenge.get("proto") != PROTOCOL_VERSION:
        raise HandshakeError(f"hub speaks protocol {challenge.get('proto')}, this SENTRY {PROTOCOL_VERSION}")
    if not hmac.compare_digest(str(challenge.get("proof", "")), _proof(token, "hub", nonce_s, nonce_h)):
        raise HandshakeError("the hub does not know the fleet token (wrong address or wrong token)")
    _write_line(sock, {"type": "auth", "proof": _proof(token, "sentry", nonce_h, nonce_s)})
    key = _session_key(token, nonce_s, nonce_h)
    link = Link(sock, reader, key, outgoing="sentry", incoming="hub", max_frame=max_frame)
    welcome = link.recv()
    if welcome is None or welcome.get("kind") != "welcome":
        raise HandshakeError("the hub refused this PC (wrong token?)")
    return link, welcome


def server_handshake(
    sock: socket.socket, token: str, hub_name: str, max_frame: int = _DEFAULT_MAX_FRAME
) -> tuple[Link, dict[str, Any]]:
    """WATCHTOWER's side of the handshake. Returns the Link and the SENTRY's hello (its name).

    The welcome is NOT sent here: the hub sends it once it has registered the PC (so the PC's first status is never
    lost). On any failure the socket is closed before the error is raised."""
    return _closing_on_error(sock, lambda reader: _server_steps(sock, reader, token, hub_name, max_frame))


def _server_steps(sock, reader, token: str, hub_name: str, max_frame: int) -> tuple[Link, dict[str, Any]]:
    hello = _expect(reader, "hello", max_frame)
    if hello.get("proto") != PROTOCOL_VERSION:
        _write_line(sock, {"type": "error", "message": f"protocol {PROTOCOL_VERSION} required"})
        raise HandshakeError(f"SENTRY speaks protocol {hello.get('proto')}, this hub {PROTOCOL_VERSION}")
    name = str(hello.get("name", "")).strip()
    nonce_s = str(hello.get("nonce", ""))
    if not name or len(nonce_s) < _NONCE_BYTES:
        raise HandshakeError("hello without a name or nonce")
    nonce_h = secrets.token_hex(_NONCE_BYTES)
    proof_h = _proof(token, "hub", nonce_s, nonce_h)
    _write_line(
        sock,
        {
            "type": "challenge",
            "proto": PROTOCOL_VERSION,
            "name": hub_name,
            "nonce": nonce_h,
            "proof": proof_h,
        },
    )
    auth = _expect(reader, "auth", max_frame)
    if not hmac.compare_digest(str(auth.get("proof", "")), _proof(token, "sentry", nonce_h, nonce_s)):
        raise HandshakeError(f"{name} at {_peer_ip(sock)} does not know the fleet token")
    key = _session_key(token, nonce_s, nonce_h)
    return Link(sock, reader, key, outgoing="hub", incoming="sentry", max_frame=max_frame), hello


def _closing_on_error(sock: socket.socket, steps):
    """Run the handshake steps with a buffered reader on the socket; if they fail, close both, then re-raise.

    Why: the reader holds its own reference to the socket, so closing only the socket would leave the connection
    open; the peer would then wait for its whole handshake timeout, and a retrying SENTRY would leak a socket."""
    reader = sock.makefile("rb")
    try:
        return steps(reader)
    except BaseException:
        reader.close()
        sock.close()
        raise


def _session_key(token: str, nonce_s: str, nonce_h: str) -> bytes:
    """Key that signs the messages of ONE connection: both nonces in it, so it is new for every connection."""
    return hmac.new(token.encode(), f"session|{nonce_s}|{nonce_h}".encode(), hashlib.sha256).digest()


def _write_line(sock: socket.socket, obj: dict[str, Any]) -> None:
    sock.sendall(json.dumps(obj, separators=(",", ":")).encode() + b"\n")


def _read_line(reader, max_frame: int) -> dict[str, Any] | None:
    """One JSON line, or None at the end of the stream. A line longer than max_frame is refused (memory guard)."""
    try:
        line = reader.readline(max_frame + 1)
    except (OSError, ValueError):
        return None
    if not line:
        return None
    if len(line) > max_frame:
        raise HandshakeError(f"message longer than {max_frame} bytes")
    try:
        obj = json.loads(line)
    except json.JSONDecodeError as err:
        raise HandshakeError("message is not JSON") from err
    if not isinstance(obj, dict):
        raise HandshakeError("message is not an object")
    return obj


def _expect(reader, kind: str, max_frame: int) -> dict[str, Any]:
    """Read one handshake line of type `kind`; anything else ends the handshake."""
    msg = _read_line(reader, max_frame)
    if msg is None:
        raise HandshakeError(f"connection closed during the handshake (waiting for {kind})")
    if msg.get("type") == "error":
        raise HandshakeError(str(msg.get("message", "refused")))
    if msg.get("type") != kind:
        raise HandshakeError(f"expected {kind}, got {msg.get('type')!r}")
    return msg


def _peer_ip(sock: socket.socket) -> str:
    try:
        return str(sock.getpeername()[0])
    except (OSError, IndexError):
        return "?"
