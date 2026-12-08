"""Live mode: the web viewer watches the Python simulator while it runs (PROJECT.md §10.1, D124).

The replay files in web/public/data/ are recordings. In live mode nothing is pre-recorded: this server runs a
`WildfireEnv` step by step and streams every frame to the browser as soon as the simulator has computed it, in the
same episode format v2 the recorder writes (D122). The viewer draws exactly what arrives.

Standard library only (`http.server` + Server-Sent Events): no web framework to install, and SSE is built into every
browser (`EventSource`). The browser only needs to *receive* frames; its few commands (pause, resume, speed) are plain
POST requests. That covers what §10.1 planned with a WebSocket.

Routes (JSON unless said otherwise):
    GET  /api/health                         → {"ok": true}
    POST /api/live   {tile, policy, seed, fleet, speed, hour, true_north, ignition, wind, paused}
                                             → {"session_id", "run_id", "map_id"}
             hour: local start hour in [0, 24) (D126 / Step 6; default: the scenario's own sampled hour)
             true_north: no map rotation / mirror (D171; default true, like the demo episodes)
             ignition: [row, col] window cell to ignite instead of the sampled one (V5 demo, D197); must burn
             wind: {"speed": m/s, "dir": degrees FROM} instead of the sampled wind (V5, D197)
             The tile and seed pick the window exactly as without them, so the map a viewer explored before
             choosing (the same tile, seed and hour) is the map the run uses.
    GET  /api/live/<id>/first                → {format_version, contract_version, header, frame}: frame 0 as recorded
             by `env.reset` (the setup view before a run: the map with the sampled ignition, nothing simulated)
    GET  /api/live/<id>/map                  → the window's map file (CHRONICLE `map_file(env)`: layers, roads, places)
    GET  /api/live/<id>/events[?from=<n>]    → text/event-stream, in order (V6: `from` = frames the viewer already has,
             so a dropped stream reconnects and continues where it stopped; a new stream replaces an older one):
             event `header`  {format_version, contract_version, header}       once
             event `frames`  [frame, ...]   the frames of one decision (5 sim-minutes), paced at `speed`
             event `ending`  {t, reason, ...}                                  once, then the stream closes
    POST /api/live/<id>/cmd  {"cmd": "pause" | "resume" | "speed", "value": sim-minutes per second}  → {"ok": true}
                             {"cmd": "wind", "speed": m/s, "dir": degrees FROM}: a wind shift in the next sim-minute,
                             through the simulator's own scheduled shift (Scenario.wind_shift: recorded as a
                             `wind_shift` event, the fire follows the new wind; V5, D197)
    POST /api/live/<id>/close                → {"ok": true}: the viewer left (map change, reload, tab closed; V6). The
             session stops at once instead of waiting to be replaced.

A frame is sent once it is complete: the frame of a decision minute gets its `decision` when the next step starts and
its reasons after that step's first minute, so the last frame of each step waits for the next step.

One live session at a time (a demo tool): a new POST replaces the previous session. The policies are the baselines of
`src/baselines/simple.py` (the trained commander plugs in here once it exists).

Run:  uv run python -m src.server.live [--port 8765]        then the viewer: npm --prefix web run dev
      and open http://localhost:5173/?live=1&tile=bank_28&policy=nearest&seed=13   (Vite forwards /api to this server)
"""

from __future__ import annotations

import argparse
import json
import re
import threading
import time
from dataclasses import dataclass, field, replace
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import numpy as np

from src.contract import CONTRACT_VERSION, EPISODE_FORMAT_VERSION
from src.env.recorder import map_file
from src.env.wildfire_env import WildfireEnv
from src.policies import get_policy, policy_names

DEFAULT_SPEED = 2.0  # sim-minutes streamed per real second (a decision every 2.5 s); the viewer can change it
MAX_SPEED = 60.0

# Trained commanders the live viewer may pick (D245): a fixed name -> model file table on the server, so a request still
# names a policy and never sends a path. Played through the policy registry's "ppo" loader, loaded once per process.
# L1 (the final commander) stays replay-only: it plans on copies of the simulator (~2 s per decision, three models).
_ROOT = Path(__file__).resolve().parents[2]
_TRAINED = {
    "U1b": "ppo:" + str(_ROOT / "experiments/20261206-2145_unitnet_U1b_imitation/model.zip"),
    "lab_ppo": "ppo:" + str(_ROOT / "experiments/20261125-1532_commander/checkpoints/full_3366240_steps.zip"),
}


_TILE_ID = re.compile(r"[A-Za-z0-9_-]+")


def _tile_dir(maps_dir: Path, tile: object) -> Path:
    """The folder of the tile a request names: only a plain tile id of a tile that exists, nothing else.

    Why: the server answers any page open in the browser (CORS *), so a request must never make it read a folder outside
    the tile catalogue, e.g. `../../somewhere` (docs/security/threat-model.md, D251).
    """
    if not isinstance(tile, str) or not _TILE_ID.fullmatch(tile) or not (maps_dir / tile / "meta.json").is_file():
        raise ValueError(f"unknown tile {tile!r}")
    return maps_dir / tile


def _spec(policy: str) -> str:
    """The registry spec of a live policy name: a trained commander's model, or the rule's own name."""
    return _TRAINED.get(policy, policy)


@dataclass
class Session:
    """One live episode: the env, the policy playing it, and the stream controls."""

    session_id: str
    run_id: str
    env: WildfireEnv
    policy: str
    rng: np.random.Generator
    obs: dict
    speed: float = DEFAULT_SPEED
    paused: threading.Event = field(default_factory=threading.Event)  # set = paused
    stopped: threading.Event = field(default_factory=threading.Event)  # set = replaced by a new session

    _pending_wind: dict | None = None  # a wind shift asked by the viewer, applied before the next decision
    _done: bool = False  # the episode has ended (kept on the session, so a reconnected stream knows it, V6)
    _stream_id: int = 0  # the newest stream; an older one (a dropped connection) stops stepping (V6)
    _stream_lock: threading.Lock = field(default_factory=threading.Lock)

    def step(self) -> bool:
        """One decision of the policy (5 physics minutes). Returns True when the episode is over."""
        env = self.env
        if self._pending_wind is not None:
            # The simulator's own scheduled shift (the same path as a sampled one): next minute, new mean wind.
            env.scenario = replace(env.scenario, wind_shift={"t_min": env.t + 1, **self._pending_wind})
            self._pending_wind = None
        action = get_policy(_spec(self.policy))(self.obs, env.action_masks(), env.fleet, self.rng)
        self.obs, _, terminated, truncated, _ = env.step(action)
        return bool(terminated or truncated)


def _reset_options(body: dict, tile: str | None) -> dict:
    """`env.reset` options of a POST /api/live body: the tile, the start hour and true north (D171).

    The same options as `scripts/make_sample_episode.py` (`demo_options`), so a live episode and a recorded one with the same tile,
    seed, hour and policy are identical frame for frame (tests/test_live_server.py)."""
    options: dict = {"true_north": bool(body.get("true_north", True))}
    if tile:
        options["tile_id"] = tile
    if body.get("hour") is not None:
        options["start_hour"] = float(body["hour"])  # out of [0, 24) → ValueError → 400
    return options


def _wind(body: dict) -> dict | None:
    """The `wind` of a request as {"new_speed_mps", "new_from_deg"} (validated), or None."""
    w = body.get("wind")
    if w is None:
        return None
    speed, direction = float(w["speed"]), float(w["dir"])
    if not 0.0 <= speed <= 40.0:
        raise ValueError(f"wind speed {speed} m/s is outside 0-40")
    return {"new_speed_mps": speed, "new_from_deg": direction % 360.0}


def _override(env: WildfireEnv, body: dict, seed: int) -> dict:
    """Apply the viewer's ignition / wind to the episode just reset (V5 demo, D197): the same window, a scenario that
    differs only in those fields, reset again. Returns the observation of the new reset."""
    changes: dict = {}
    if body.get("ignition") is not None:
        r, c = (int(v) for v in body["ignition"])
        n = env.window.fuel.shape[0]
        if not (0 <= r < n and 0 <= c < n):
            raise ValueError(f"ignition ({r}, {c}) is outside the {n}x{n} window")
        if env.window.fuel[r, c] < 0:
            raise ValueError("that cell cannot burn (water, rock, road or bare ground): pick another one")
        changes["ignitions"] = [(r, c)]
        changes["ignition_times"] = [0]
    wind = _wind(body)
    if wind is not None:
        changes["wind_speed_mps"] = wind["new_speed_mps"]
        changes["wind_from_deg"] = wind["new_from_deg"]
    scenario = replace(env.scenario, **changes)
    obs, _ = env.reset(seed=seed, options={"scenario": scenario, "window": env.window})
    return obs


class LiveServer:
    """Owns the envs (one per split, loading the tiles once) and the current session."""

    def __init__(self) -> None:
        self.envs: dict[str, WildfireEnv] = {}
        self.session: Session | None = None
        self.lock = threading.Lock()
        self.count = 0

    def start(self, body: dict) -> Session:
        """POST /api/live: a new episode on the asked tile / policy / seed (replaces the current session)."""
        policy = str(body.get("policy") or "nearest")
        # Registered names only: a request must never make the server load a model file from a path it sends.
        if policy not in policy_names() and policy not in _TRAINED:
            raise ValueError(f"unknown policy {policy!r}; one of {sorted([*policy_names(), *_TRAINED])}")
        seed = int(body.get("seed") or 0)
        tile = body.get("tile") or None
        split = str(body.get("split") or "train")
        if tile:
            from src.config import load_config
            from src.mapprep.catalog import MAPS_DIR, tile_split
            from src.mapprep.tilemap import TileMap

            split = tile_split(TileMap.load(_tile_dir(MAPS_DIR, tile)), load_config())
        if split == "test":
            raise ValueError("the frozen test tiles never appear in the viewer")
        with self.lock:
            if self.session is not None:
                self.session.stopped.set()
            key = f"{split}|{body.get('fleet') or ''}"
            if key not in self.envs:  # loading the tiles takes a few seconds: once per split and fleet
                self.envs[key] = WildfireEnv(
                    record=True, policy_name=policy, split=split, fleet=body.get("fleet")
                )
            env = self.envs[key]
            env.policy_name = policy
            obs, _ = env.reset(seed=seed, options=_reset_options(body, tile))
            if body.get("ignition") is not None or body.get("wind") is not None:
                obs = _override(env, body, seed)
            self.count += 1
            run_id = f"live_{env.window.tile_id}_{policy}_s{seed}"
            env.recorder.header["run_id"] = run_id
            speed = float(np.clip(float(body.get("speed") or DEFAULT_SPEED), 0.1, MAX_SPEED))
            self.session = Session(
                f"s{self.count}", run_id, env, policy, np.random.default_rng(seed), obs, speed
            )
            if body.get("paused"):  # the setup view: nothing runs until the viewer resumes
                self.session.paused.set()
            return self.session

    def _close(self, session_id: str) -> None:
        """POST /api/live/<id>/close: stop that session now (V6). Unknown or already replaced ids are ignored."""
        with self.lock:
            session = self.session
            if session is not None and session.session_id == session_id:
                session.stopped.set()
                self.session = None

    def get(self, session_id: str) -> Session:
        session = self.session
        if session is None or session.session_id != session_id:
            raise KeyError(session_id)
        return session


class Handler(BaseHTTPRequestHandler):
    """HTTP routes of the module docstring. `server.live` is the LiveServer."""

    server_version = "WildfireLive/1"

    # ------------------------------------------------------------ helpers
    def _json(self, status: int, data: object) -> None:
        body = json.dumps(data, separators=(",", ":")).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(body)

    def _body(self) -> dict:
        size = int(self.headers.get("Content-Length") or 0)
        return json.loads(self.rfile.read(size) or b"{}") if size else {}

    def _event(self, name: str, data: object) -> None:
        """One Server-Sent Event: `event: <name>` + one `data:` line of JSON + a blank line."""
        payload = json.dumps(data, separators=(",", ":"))
        self.wfile.write(f"event: {name}\ndata: {payload}\n\n".encode())
        self.wfile.flush()

    def log_message(self, fmt: str, *args) -> None:  # quieter console: one line per request, no noise for SSE
        if not self.path.endswith("/events"):
            super().log_message(fmt, *args)

    # ------------------------------------------------------------ routes
    def do_OPTIONS(
        self,
    ) -> None:  # CORS preflight (when the viewer is served from another port without the proxy)
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.end_headers()

    def do_GET(self) -> None:
        live: LiveServer = self.server.live  # type: ignore[attr-defined]
        if self.path == "/api/health":
            return self._json(200, {"ok": True})
        path, _, query = self.path.partition("?")
        m = re.fullmatch(r"/api/live/(\w+)/(map|events|first)", path)
        if not m:
            return self._json(404, {"error": f"no route {self.path}"})
        try:
            session = live.get(m.group(1))
        except KeyError:
            return self._json(404, {"error": f"no live session {m.group(1)}"})
        if m.group(2) == "map":
            return self._json(200, map_file(session.env))
        if m.group(2) == "first":
            recorder = session.env.recorder
            return self._json(
                200,
                {
                    "format_version": EPISODE_FORMAT_VERSION,
                    "contract_version": CONTRACT_VERSION,
                    "header": recorder.header,
                    "frame": recorder.frames[0],
                },
            )
        self._stream(session, _from_frame(query))

    def do_POST(self) -> None:
        live: LiveServer = self.server.live  # type: ignore[attr-defined]
        try:
            body = self._body()
            if self.path == "/api/live":
                session = live.start(body)
                return self._json(
                    200,
                    {
                        "session_id": session.session_id,
                        "run_id": session.run_id,
                        "map_id": session.env.window.tile_id,
                    },
                )
            closing = re.fullmatch(r"/api/live/(\w+)/close", self.path)
            if closing:
                live._close(closing.group(1))
                return self._json(200, {"ok": True})
            m = re.fullmatch(r"/api/live/(\w+)/cmd", self.path)
            if not m:
                return self._json(404, {"error": f"no route {self.path}"})
            session = live.get(m.group(1))
            cmd = body.get("cmd")
            if cmd == "pause":
                session.paused.set()
            elif cmd == "resume":
                session.paused.clear()
            elif cmd == "wind":
                session._pending_wind = _wind({"wind": body})
            elif cmd == "speed":
                session.speed = float(np.clip(float(body.get("value") or DEFAULT_SPEED), 0.1, MAX_SPEED))
            else:
                return self._json(400, {"error": f"unknown command {cmd!r}"})
            return self._json(200, {"ok": True})
        except KeyError as exc:
            return self._json(404, {"error": f"no live session {exc}"})
        except ValueError as exc:
            return self._json(400, {"error": str(exc)})

    def _stream(self, session: Session, start: int = 0) -> None:
        """GET /api/live/<id>/events: run the episode and send each decision's frames as soon as they are complete.

        `start` = frames the viewer already has (a reconnect, V6): only the later ones are sent. A newer stream of the
        same session takes over; this one then returns without stepping the env again."""
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-cache")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        recorder = session.env.recorder
        try:
            self._event(
                "header",
                {
                    "format_version": EPISODE_FORMAT_VERSION,
                    "contract_version": CONTRACT_VERSION,
                    "header": recorder.header,
                },
            )
            with session._stream_lock:
                session._stream_id += 1
                me = session._stream_id
            sent = max(0, min(start, len(recorder.frames) - 1))
            while not session.stopped.is_set() and session._stream_id == me:
                if session.paused.is_set():
                    time.sleep(0.1)
                    continue
                with session._stream_lock:
                    if session._stream_id != me:
                        break
                    if not session._done:
                        session._done = session.step()
                done = session._done
                ready = (
                    len(recorder.frames) if done else len(recorder.frames) - 1
                )  # the last one waits (docstring)
                batch = recorder.frames[sent:ready]
                if batch:
                    self._event("frames", batch)
                    sent = ready
                    time.sleep(len(batch) / session.speed)  # one frame = one sim-minute
                if done and sent == len(recorder.frames):
                    self._event("ending", recorder.ending)
                    break
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            pass  # the browser closed the page or started another episode


def _from_frame(query: str) -> int:
    """The `from=<n>` of an events URL (frames the viewer already has), 0 when absent or malformed."""
    match = re.search(r"(?:^|&)from=(\d+)", query)
    return int(match.group(1)) if match else 0


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()
    server = ThreadingHTTPServer((args.host, args.port), Handler)
    server.daemon_threads = True
    server.live = LiveServer()  # type: ignore[attr-defined]
    print(f"live simulator on http://{args.host}:{args.port}/api (Ctrl+C to stop)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
