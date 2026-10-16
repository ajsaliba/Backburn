"""Episode setup: everything the C++ simulator needs to start the SAME episode as a Python WildfireEnv.

Python keeps doing what is not physics: loading tiles, sampling the scenario (or reading a frozen test/val
entry), map variation, placing bases / dip sites / water points, and drawing the per-cell ROS noise.
`export_setup(env)` reads those results from a freshly reset WildfireEnv and packs them as plain JSON:

    {"config": cfg,                      # configs/*.yaml as loaded by src/config.py (single source of truth)
     "seed": int,                        # episode seed (C++ seeds its own generator with it)
     "map": {"id", "h", "w", "elevation", "fuel", "landcover", "value", "load_mult"},   # flat row-major
     "scenario": {"moisture", "start_hour", "wind_speed_mps", "wind_from_deg", "wind_shift",
                  "ignitions", "ignition_times"},
     "units": {"arrive_min": [per slot]},  # alarm + turnout
     "logistics": {"staging", "heli_base", "station", "dip_sites", "water_points"},   # metres, window frame
     "ros_factor": [...],                # per-cell lognormal ROS noise drawn by Python
     "header_config": {...},             # episode-file header config (sim_version, config_hash, scenario...)
     "record": bool, "policy": str}
"""

from __future__ import annotations

import numpy as np

from src.config import config_hash
from src.env.wildfire_env import WildfireEnv


def _xy(point) -> list[float]:
    return [float(point[0]), float(point[1])]


def export_setup(env: WildfireEnv, record: bool = False, policy: str = "unknown") -> dict:
    """Pack the episode that `env` was just reset to (call right after env.reset())."""
    window, sc = env.window, env.scenario
    shift = sc.wind_shift
    return {
        "config": env.cfg,
        "seed": int(env.episode_seed),
        "map": {
            "id": window.tile_id,
            "h": int(window.shape[0]),
            "w": int(window.shape[1]),
            "elevation": window.elevation.astype(np.float32).ravel().tolist(),
            "fuel": window.fuel.astype(int).ravel().tolist(),
            "landcover": window.landcover.astype(int).ravel().tolist(),
            "value": window.value.astype(np.float32).ravel().tolist(),
            "load_mult": window.load_mult.astype(np.float32).ravel().tolist(),
        },
        "scenario": {
            "moisture": sc.moisture,
            "start_hour": float(sc.start_hour),
            "wind_speed_mps": float(sc.wind_speed_mps),
            "wind_from_deg": float(sc.wind_from_deg),
            "wind_shift": None if not shift else {k: float(v) for k, v in shift.items()},
            "ignitions": [[int(r), int(c)] for r, c in sc.ignitions],
            "ignition_times": [int(t) for t in env.ignition_times],
        },
        "units": {"arrive_min": [float(u.arrive_min) for u in env.units]},
        "logistics": {
            "staging": _xy(env.staging),
            "heli_base": _xy(env.heli_base),
            "station": _xy(env.station),
            "dip_sites": [_xy(p) for p in env.dip_sites],
            "water_points": [_xy(p) for p in env.water_points],
        },
        "ros_factor": env.fire.ros_factor.astype(np.float32).ravel().tolist(),
        "header_config": {
            "sim_version": env.cfg["sim"]["sim_version"],
            "config_hash": config_hash(env.cfg),
            "scenario": sc.to_dict(),
            "fleet": env.cfg["units"]["fleet"],
            "drones_enabled": bool(env.cfg["units"]["drone"]["enabled"]),
            "crew_routing": env.cfg["units"]["crew"]["routing"],
            "bases": {
                "helibase": _xy(env.heli_base),
                "station": _xy(env.station),
                "staging": _xy(env.staging),
            },
        },
        "record": bool(record),
        "policy": policy,
    }
