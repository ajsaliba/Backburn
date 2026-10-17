"""Python side of the Unreal wildfire simulator: a Gymnasium env that talks to the bridge.

Start a simulator, then use it like any Gymnasium env (MaskablePPO reads action_masks()):

    # headless training server (no window): one process serves many envs, one thread each
    UnrealEditor-Cmd.exe Wildfire.uproject -run=WildfireServer -port=7777

    # or the 3D viewer (Play in editor / packaged game): the RL agent commands what you watch
    from wildfire_client import UnrealWildfireEnv
    env = UnrealWildfireEnv(port=7777)
    obs, info = env.reset(seed=3, options={"tile": "chouf_01", "variation": 0})
    obs, reward, terminated, truncated, info = env.step(env.action_space.sample(mask=...))

Protocol (see Source/WildfireSim/Public/Bridge/WildfireBridge.h): 4-byte little-endian length +
payload; JSON requests; replies are JSON, followed by the observation bytes when "binary" > 0:
float32 grid[14*128*128] | float32 vec[85] | uint8 mask[sum(nvec)].

CLI:
    python Tools/wildfire_client.py --check            random legal actions for one episode, print the outcome
    python Tools/wildfire_client.py --bench 200        decisions/s over 200 steps
    python Tools/wildfire_client.py --parallel 10 --bench 200   10 envs at once on one server (aggregate decisions/s)
    python Tools/wildfire_client.py --live --seed 4    drive the 3D viewer with random legal actions
"""

from __future__ import annotations

import argparse
import json
import socket
import struct
import time
from typing import Any

import numpy as np

try:  # Gymnasium is optional: without it the class still works, just without spaces.
    import gymnasium as gym
    from gymnasium import spaces

    _Base = gym.Env
except ImportError:  # pragma: no cover
    gym = None
    spaces = None
    _Base = object

GRID_SHAPE = (14, 128, 128)  # contract v1


class UnrealWildfireEnv(_Base):
    """Gymnasium env backed by the Unreal simulator (headless server or live viewer)."""

    metadata = {"render_modes": []}

    def __init__(
        self,
        host: str = "127.0.0.1",
        port: int = 7777,
        reset_options: dict | None = None,
        record: str | None = None,
    ):
        self.sock = socket.create_connection((host, port), timeout=600)
        self.sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        self.reset_options = reset_options or {}
        self.record = record
        hello = self._request({"cmd": "hello"})[0]
        if hello.get("contract_version") != 1:
            raise RuntimeError(
                f"simulator speaks contract {hello.get('contract_version')}, this client speaks 1"
            )
        self.nvec = np.array(hello["nvec"], dtype=np.int64)
        self.vec_dim = int(hello["vec_dim"])
        self.mask_len = int(hello["mask_len"])
        self.config_hash = hello.get("config_hash")
        self._mask = np.ones(self.mask_len, dtype=bool)
        if spaces is not None:
            self.observation_space = spaces.Dict(
                {
                    "grid": spaces.Box(0.0, 1.0, GRID_SHAPE, np.float32),
                    "vec": spaces.Box(-1.0, 2.0, (self.vec_dim,), np.float32),
                }
            )
            self.action_space = spaces.MultiDiscrete(self.nvec)

    # ---------------------------------------------------------------- framing
    def _send(self, payload: bytes) -> None:
        self.sock.sendall(struct.pack("<I", len(payload)) + payload)

    def _recv_exact(self, n: int) -> bytes:
        chunks, got = [], 0
        while got < n:
            chunk = self.sock.recv(min(n - got, 1 << 20))
            if not chunk:
                raise ConnectionError("simulator closed the connection")
            chunks.append(chunk)
            got += len(chunk)
        return b"".join(chunks)

    def _recv(self) -> bytes:
        (n,) = struct.unpack("<I", self._recv_exact(4))
        return self._recv_exact(n)

    def _request(self, message: dict) -> tuple[dict, bytes | None]:
        self._send(json.dumps(message).encode("utf-8"))
        reply = json.loads(self._recv().decode("utf-8"))
        if not reply.get("ok", False):
            raise RuntimeError(f"simulator error: {reply.get('error')}")
        blob = self._recv() if reply.get("binary", 0) > 0 else None
        return reply, blob

    def _decode(self, blob: bytes) -> dict[str, np.ndarray]:
        n_grid = int(np.prod(GRID_SHAPE))
        grid = np.frombuffer(blob, dtype="<f4", count=n_grid).reshape(GRID_SHAPE)
        vec = np.frombuffer(blob, dtype="<f4", count=self.vec_dim, offset=n_grid * 4)
        self._mask = np.frombuffer(
            blob, dtype=np.uint8, count=self.mask_len, offset=(n_grid + self.vec_dim) * 4
        ).astype(bool)
        return {"grid": grid.copy(), "vec": vec.copy()}

    # ---------------------------------------------------------------- Gymnasium API
    def reset(self, *, seed: int | None = None, options: dict | None = None):
        if gym is not None:
            super().reset(seed=seed)
        message: dict[str, Any] = {"cmd": "reset", **self.reset_options, **(options or {})}
        if seed is not None:
            message["seed"] = int(seed)
        if self.record:
            message["record"] = self.record
        reply, blob = self._request(message)
        info = reply["info"]
        info["scenario"] = reply.get("scenario", {})
        return self._decode(blob), info

    def step(self, action):
        reply, blob = self._request({"cmd": "step", "action": [int(a) for a in np.asarray(action).ravel()]})
        return (
            self._decode(blob),
            float(reply["reward"]),
            bool(reply["terminated"]),
            bool(reply["truncated"]),
            reply["info"],
        )

    def action_masks(self) -> np.ndarray:
        """Flat mask in MaskablePPO's MultiDiscrete layout (per slot: 64 sectors, then the modes)."""
        return self._mask.copy()

    def save_episode(self) -> str:
        return self._request({"cmd": "save_episode"})[0]["path"]

    def close(self) -> None:
        try:
            self._request({"cmd": "close"})
        except Exception:  # noqa: BLE001 - closing anyway
            pass
        self.sock.close()


def random_legal_action(nvec: np.ndarray, mask: np.ndarray, rng: np.random.Generator) -> np.ndarray:
    """Sample each MultiDiscrete component among its legal values."""
    action, offset = [], 0
    for n in nvec:
        legal = np.flatnonzero(mask[offset : offset + n])
        action.append(int(rng.choice(legal)) if len(legal) else 0)
        offset += n
    return np.array(action, dtype=np.int64)


def parallel_bench(port: int, workers: int, steps: int) -> None:
    """N envs on one server at once (like SubprocVecEnv workers): aggregate decisions/s."""
    import threading

    counts = [0] * workers

    def run(index: int) -> None:
        env = UnrealWildfireEnv(port=port, reset_options={"variation": 1})
        rng = np.random.default_rng(index)
        env.reset(seed=1000 + index)
        for _ in range(steps):
            _, _, terminated, truncated, _ = env.step(random_legal_action(env.nvec, env.action_masks(), rng))
            counts[index] += 1
            if terminated or truncated:
                env.reset(seed=int(rng.integers(1 << 30)))
        env.close()

    threads = [threading.Thread(target=run, args=(i,)) for i in range(workers)]
    t0 = time.perf_counter()
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    elapsed = time.perf_counter() - t0
    total = sum(counts)
    print(
        f"{workers} parallel envs: {total} decisions in {elapsed:.2f} s = {total / elapsed:.1f} decisions/s aggregate"
    )


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--port", type=int, default=7777)
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--tile", default="")
    parser.add_argument("--check", action="store_true", help="play one episode with random legal actions")
    parser.add_argument("--bench", type=int, default=0, help="measure decisions/s over this many steps")
    parser.add_argument("--live", action="store_true", help="drive the 3D viewer (same as --check, slower)")
    parser.add_argument("--record", default=None, help="policy name: the simulator records the episode file")
    parser.add_argument(
        "--parallel",
        type=int,
        default=0,
        help="N envs at once (aggregate throughput, with --bench steps each)",
    )
    args = parser.parse_args()

    if args.parallel:
        parallel_bench(args.port, args.parallel, args.bench or 200)
        return

    options = {"variation": 0}
    if args.tile:
        options["tile"] = args.tile
    env = UnrealWildfireEnv(port=args.port, reset_options=options, record=args.record)
    rng = np.random.default_rng(args.seed)
    print(f"connected: nvec={env.nvec.tolist()} vec_dim={env.vec_dim} config={env.config_hash}")
    obs, info = env.reset(seed=args.seed)
    print(f"scenario: {info['scenario']}")
    assert obs["grid"].shape == GRID_SHAPE and obs["vec"].shape == (env.vec_dim,)

    steps, ret, t0 = 0, 0.0, time.perf_counter()
    limit = args.bench if args.bench else 10_000
    while steps < limit:
        obs, reward, terminated, truncated, info = env.step(
            random_legal_action(env.nvec, env.action_masks(), rng)
        )
        steps += 1
        ret += reward
        if terminated or truncated:
            print(
                f"episode end after {steps} decisions: {'fire out' if terminated else 'truncated (6 h)'}, "
                f"return {ret:.3f}, burned {info['burned_ha']:.1f} ha, value lost {info['value_lost']:.0f}"
            )
            if args.record:
                print(f"episode file: {env.save_episode()}")
            if not args.bench:
                break
            obs, info = env.reset(seed=int(rng.integers(1 << 30)))
            ret = 0.0
    elapsed = time.perf_counter() - t0
    print(f"{steps} decisions in {elapsed:.2f} s = {steps / elapsed:.1f} decisions/s (one client)")
    env.close()


if __name__ == "__main__":
    main()
