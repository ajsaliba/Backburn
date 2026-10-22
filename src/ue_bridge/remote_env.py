"""UnrealWildfireEnv — a Gymnasium env whose physics run in the C++ / Unreal Engine simulator.

Drop-in for src.env.wildfire_env.WildfireEnv (same spaces, masks, info keys, reward):

    env = UnrealWildfireEnv(transport="headless")         # C++ core subprocess (tests, fast training)
    env = UnrealWildfireEnv(transport="tcp", port=7777)    # Unreal game/editor in Bridge mode (watch it)
    obs, info = env.reset(seed=0)
    obs, r, terminated, truncated, info = env.step(env.action_space.sample(mask=...))

How a reset works: a local Python WildfireEnv samples the scenario exactly as in training (tiles, split,
map variation, frozen test/val specs via options={"spec": ...}); its result is exported with
src.ue_bridge.setup.export_setup and sent to the simulator, which runs every step from there.
"""

from __future__ import annotations

import gzip
import json
from pathlib import Path

import gymnasium as gym
import numpy as np

from src.contract import N_CHANNELS
from src.contract import WINDOW_CELLS_V1 as MAP_CELLS  # sim-v1 C++ core: contract v1 grid
from src.env.recorder import save_map_json
from src.env.wildfire_env import WildfireEnv
from src.ue_bridge.setup import export_setup
from src.ue_bridge.transport import HeadlessTransport, TcpTransport


class UnrealWildfireEnv(gym.Env):
    metadata = {"render_modes": []}

    def __init__(
        self,
        transport: str = "headless",
        host: str = "127.0.0.1",
        port: int = 7777,
        exe: str | Path | None = None,
        record: bool = False,
        policy_name: str = "unknown",
        **local_kwargs,
    ):
        """
        transport: "headless" (wf_core_server subprocess) or "tcp" (running Unreal, AWildfireSimActor in Bridge mode)
        local_kwargs: passed to the scenario-sampling WildfireEnv (config_overrides, map_source, split, ...)
        """
        super().__init__()
        self.local = WildfireEnv(**local_kwargs)
        self.cfg = self.local.cfg
        self.fleet = self.local.fleet
        self.observation_space = self.local.observation_space
        self.action_space = self.local.action_space
        self.record = record
        self.policy_name = policy_name
        self.link = TcpTransport(host, port) if transport == "tcp" else HeadlessTransport(exe)
        hello, _ = self.link.request({"cmd": "hello"})
        if hello["contract_version"] != 1:
            raise RuntimeError(f"simulator speaks contract v{hello['contract_version']}, Python v1")
        self.simulator = hello["simulator"]
        self._mask = np.ones(int(np.sum(self.action_space.nvec)), dtype=bool)

    # ---------------------------------------------------------------- Gymnasium API
    def reset(self, *, seed: int | None = None, options: dict | None = None):
        super().reset(seed=seed)
        self.local.reset(seed=seed, options=options)
        setup = export_setup(self.local, record=self.record, policy=self.policy_name)
        reply, body = self.link.request({"cmd": "reset", "setup": setup})
        return self._obs(reply, body), reply["info"]

    def step(self, action):
        action = [int(a) for a in np.asarray(action, dtype=np.int64).reshape(-1)]
        reply, body = self.link.request({"cmd": "step", "action": action})
        return (
            self._obs(reply, body),
            float(reply["reward"]),
            bool(reply["terminated"]),
            bool(reply["truncated"]),
            reply["info"],
        )

    def action_masks(self) -> np.ndarray:
        """Flat boolean mask over all MultiDiscrete choices (MaskablePPO format)."""
        return self._mask.copy()

    def close(self):
        self.link.close()

    # ---------------------------------------------------------------- extras
    def _obs(self, reply: dict, body: bytes) -> dict:
        grid = np.frombuffer(body, dtype="<f4").reshape(N_CHANNELS, MAP_CELLS, MAP_CELLS).copy()
        self._mask = np.asarray(reply["mask"], dtype=bool)
        return {"grid": grid, "vec": np.asarray(reply["vec"], dtype=np.float32)}

    def debug_arrays(self, names: list[str]) -> dict[str, np.ndarray]:
        """Raw simulator arrays (state, ros, tan_slope, upslope, threat, ros_factor, burn_age, wet_left,
        edge_progress, crown) — for the parity tests in tests/test_ue_core.py."""
        reply, body = self.link.request({"cmd": "debug", "what": names})
        out = {}
        for a in reply["arrays"]:
            raw = body[int(a["offset"]) : int(a["offset"]) + int(a["nbytes"])]
            arr = np.frombuffer(raw, dtype=np.uint8 if a["dtype"] == "uint8" else "<f4")
            grid = arr.reshape(-1, MAP_CELLS, MAP_CELLS)
            out[a["name"]] = grid[0] if grid.shape[0] == 1 else grid  # [128,128] or [8,128,128]
        return out

    def episode(self) -> dict:
        """The episode file recorded by the simulator (needs record=True)."""
        _, body = self.link.request({"cmd": "episode"})
        return json.loads(body.decode("utf-8"))

    def save_recording(self, out_dir: Path, run_id: str) -> tuple[Path, Path]:
        """Write runs/<run_id>.json.gz + maps/<map_id>.json for the web viewer (same layout as WildfireEnv)."""
        local = self.local
        map_path = save_map_json(
            local.window, local.window.tile_id, out_dir / "maps" / f"{local.window.tile_id}.json",
            extra={"staging": list(local.staging), "heli_base": list(local.heli_base),
                   "dip_sites": local.dip_sites[:20].round(1).tolist(),
                   "water_points": local.water_points[:50].round(1).tolist()},
        )  # fmt: skip
        run_path = out_dir / "runs" / f"{run_id}.json.gz"
        run_path.parent.mkdir(parents=True, exist_ok=True)
        with gzip.open(run_path, "wt", encoding="utf-8") as fh:
            json.dump(self.episode(), fh, separators=(",", ":"))
        return map_path, run_path
