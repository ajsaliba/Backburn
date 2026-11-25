"""SIGNAL (D228): the handshake accepts only peers with the token, and sealed messages cannot be forged or replayed."""

from __future__ import annotations

import json
import socket
import threading

import pytest

from src.fleet import signal as sig

TOKEN = "correct horse battery staple"


def _pair():
    """Two connected sockets with a timeout, so a broken test fails instead of hanging."""
    a, b = socket.socketpair()
    a.settimeout(5)
    b.settimeout(5)
    return a, b


def _handshake(client_token=TOKEN, hub_token=TOKEN):
    """Run both sides of the handshake in two threads; return (client result, server result) or the exceptions."""
    a, b = _pair()
    out: dict = {}

    def hub():
        try:
            link, hello = sig.server_handshake(b, hub_token, "admin-1")
            link.send({"kind": "welcome", "hub": "admin-1"})
            out["hub"] = (link, hello)
        except Exception as err:  # noqa: BLE001 - the test inspects it
            out["hub"] = err
            b.close()

    t = threading.Thread(target=hub)
    t.start()
    try:
        out["sentry"] = sig.client_handshake(a, client_token, "pc-chouf")
    except Exception as err:  # noqa: BLE001
        out["sentry"] = err
        a.close()
    t.join(5)
    return out["sentry"], out["hub"]


def test_handshake_succeeds_with_the_same_token():
    (s_link, welcome), (h_link, hello) = _handshake()
    assert welcome == {"kind": "welcome", "hub": "admin-1"}
    assert hello["name"] == "pc-chouf" and hello["proto"] == sig.PROTOCOL_VERSION
    s_link.send({"kind": "status", "status": {"state": "running"}})
    assert h_link.recv() == {"kind": "status", "status": {"state": "running"}}
    h_link.send({"kind": "command", "id": "c1", "cmd": "pause", "args": {}, "by": "admin"})
    assert s_link.recv()["cmd"] == "pause"


def test_wrong_token_is_refused_on_both_sides():
    sentry, hub = _handshake(client_token="wrong")
    assert isinstance(sentry, sig.HandshakeError)  # the SENTRY sees the hub's proof does not match its token
    assert isinstance(hub, sig.HandshakeError)  # the hub never receives a valid auth


def test_protocol_mismatch_is_refused():
    a, b = _pair()
    a.sendall(json.dumps({"type": "hello", "proto": 99, "name": "x", "nonce": "0" * 32}).encode() + b"\n")
    with pytest.raises(sig.HandshakeError, match="protocol"):
        sig.server_handshake(b, TOKEN, "admin-1")


def _raw_frame(link_from: sig.Link, body: dict) -> dict:
    """What `send` would put on the wire, captured instead of sent (to tamper with it)."""
    captured = {}
    real = sig._write_line
    sig._write_line = lambda _sock, obj: captured.setdefault("frame", obj)
    try:
        link_from.send(body)
    finally:
        sig._write_line = real
    return captured["frame"]


def test_tampered_message_is_refused():
    (s_link, _), (h_link, _) = _handshake()
    frame = _raw_frame(h_link, {"kind": "command", "id": "c1", "cmd": "pause", "args": {}, "by": "admin"})
    frame["body"] = frame["body"].replace("pause", "stop")  # an attacker on the LAN changes the command
    h_link.sock.sendall(json.dumps(frame).encode() + b"\n")
    with pytest.raises(sig.HandshakeError, match="signature"):
        s_link.recv()


def test_replayed_message_is_refused():
    (s_link, _), (h_link, _) = _handshake()
    frame = _raw_frame(h_link, {"kind": "command", "id": "c1", "cmd": "stop", "args": {}, "by": "admin"})
    line = json.dumps(frame).encode() + b"\n"
    h_link.sock.sendall(line)
    assert s_link.recv()["cmd"] == "stop"
    h_link.sock.sendall(line)  # the same, correctly signed message a second time
    with pytest.raises(sig.HandshakeError, match="out of order"):
        s_link.recv()


def test_oversized_message_is_refused():
    (s_link, _), (h_link, _) = _handshake()
    s_link._max = 100
    h_link.send({"kind": "event", "message": "x" * 500})
    with pytest.raises(sig.HandshakeError, match="longer"):
        s_link.recv()


def test_closed_connection_reads_as_none():
    (s_link, _), (h_link, _) = _handshake()
    h_link.close()
    assert s_link.recv() is None


def test_read_token_order(tmp_path, monkeypatch):
    cfg = {"env": "WILDFIRE_FLEET_TOKEN_TEST", "file": ".fleet-token"}
    monkeypatch.delenv(cfg["env"], raising=False)
    with pytest.raises(sig.HandshakeError, match="no fleet token"):
        sig.read_token(None, cfg, tmp_path)
    (tmp_path / ".fleet-token").write_text("from-file\n", encoding="utf-8")
    assert sig.read_token(None, cfg, tmp_path) == "from-file"
    monkeypatch.setenv(cfg["env"], "from-env")
    assert sig.read_token(None, cfg, tmp_path) == "from-env"
    assert sig.read_token("explicit", cfg, tmp_path) == "explicit"
