"""Realism diagnostics (REALISM_BRIEF Part A, 2026-10-15). Measures the simulator; changes nothing in it.

Three questions, each answered from the same probe episodes:
- A1 direction: does a fire lean the way physics says? Downwind when the wind factor φw beats the slope
  factor φs at the ignition, upslope when φs wins. Measured as the angle between the vector
  ignition → centroid of the burned area and the expected direction, at 1 h and 3 h.
- A2 unburned islands: why are cells inside a fire's perimeter not burned (yet)?
- A3 difficulty: how big do fires get, how many go out, how many reach the window edge, how fast do units
  arrive, and in what share of scenarios do the commander's decisions still change the outcome?

Conventions (the ones being checked): compass bearings, 0 = north, clockwise; rows grow SOUTH, columns grow
EAST; the wind is a meteorological "from" direction, so it blows TOWARDS from + 180°.

CLI: scripts/realism_audit.py. Report: docs/audit/2026-10-16-realism.md.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
from scipy import ndimage

from src.contract import CELL_AREA_HA, CELL_SIZE_M, MAP_CELLS, CellState, UnitStatus
from src.env.wildfire_env import WildfireEnv
from src.fire.rothermel import MPS_TO_FT_PER_MIN
from src.fire.terrain import NEIGHBOR_BEARINGS, bearing_to_vector
from src.units.crew import Crew
from src.units.helicopter import Helicopter

BURNING, BURNED, WET, FIREBREAK, NONFUEL, UNBURNED = (
    int(CellState.BURNING), int(CellState.BURNED), int(CellState.WET),
    int(CellState.FIREBREAK), int(CellState.NONFUEL), int(CellState.UNBURNED),
)  # fmt: skip
SNAPSHOT_MIN = (60, 180, 360)  # 1 h, 3 h, 6 h


# ------------------------------------------------------------------ angles
def angle_diff(a_deg: float, b_deg: float) -> float:
    """Signed difference a − b folded into [−180, 180)."""
    return float((a_deg - b_deg + 180.0) % 360.0 - 180.0)


def vector_bearing(east: float, north: float) -> float:
    """Compass bearing of an (east, north) vector."""
    return float(np.degrees(np.arctan2(east, north)) % 360.0)


def main_component(state: np.ndarray, rc: tuple[int, int]) -> np.ndarray:
    """Boolean mask of the burning/burned cells 8-connected to cell `rc` (the fire that started there).

    Why one component: a second ignition (19 of 60 val scenarios) or a far spot fire would pull the centroid.
    """
    affected = np.isin(state, [BURNING, BURNED])
    labels, _ = ndimage.label(affected, structure=np.ones((3, 3)))
    lab = labels[rc]
    return labels == lab if lab > 0 else np.zeros_like(affected)


def lean(mask: np.ndarray, rc: tuple[int, int]) -> tuple[float, float]:
    """(bearing °, distance m) of the vector ignition cell → centroid of `mask`."""
    rows, cols = np.nonzero(mask)
    if rows.size == 0:
        return float("nan"), 0.0
    east = (cols.mean() - rc[1]) * CELL_SIZE_M
    north = -(rows.mean() - rc[0]) * CELL_SIZE_M  # rows grow south
    return vector_bearing(east, north), float(np.hypot(east, north))


# ------------------------------------------------------------------ wind and slope factors
def wind_slope_factors(env: WildfireEnv, rc: tuple[int, int], radius: int = 0) -> dict:
    """Rothermel wind factor φw and slope factor φs at an ignition (mean over a (2·radius+1)² box).

    Mirrors the two lines of src/fire/ros_field.directional_ros that build φw and φs, for the cells around
    `rc`, with the env's CURRENT moisture-independent inputs (φw and φs do not depend on moisture).
    The slope factor is a vector: φs times the unit vector of each cell's upslope bearing, averaged.
    """
    table, window = env.table, env.window
    r0, r1 = max(rc[0] - radius, 0), min(rc[0] + radius + 1, MAP_CELLS)
    c0, c1 = max(rc[1] - radius, 0), min(rc[1] + radius + 1, MAP_CELLS)
    fuel = window.fuel[r0:r1, c0:c1]
    ok = fuel >= 0
    if not ok.any():
        return {"phi_w": 0.0, "phi_s": 0.0, "upslope_deg": float("nan"), "tan_slope": 0.0}
    f = np.where(ok, fuel, 0)
    lm = np.clip(window.load_mult[r0:r1, c0:c1], table.load_bins[0], table.load_bins[-1])
    beta_ratio = table.beta_ratio[f] * lm
    midflame = env.wind_speed * table.waf[f] * MPS_TO_FT_PER_MIN
    phi_w = table.wind_c[f] * np.power(midflame, table.wind_b[f]) * beta_ratio ** (-table.wind_e[f])
    tan = np.minimum(env.tan_slope[r0:r1, c0:c1].astype(np.float64), table.caps["max_tan_slope"])
    phi_s = table.slope_k[f] * lm**-0.3 * tan**2
    se, sn = bearing_to_vector(env.upslope[r0:r1, c0:c1])
    ve, vn = (phi_s * se)[ok].mean(), (phi_s * sn)[ok].mean()
    return {
        "phi_w": float(phi_w[ok].mean()),
        "phi_s": float(np.hypot(ve, vn)),
        "upslope_deg": vector_bearing(ve, vn),
        "tan_slope": float(env.tan_slope[r0:r1, c0:c1][ok].mean()),
    }


def ros_head_bearing(env: WildfireEnv, mask: np.ndarray) -> float:
    """Direction the CURRENT ROS field pushes the cells of `mask`, summed over them.

    For every cell, Σ_k ROS_k · (unit vector of neighbour bearing k) points to its head-fire direction (the
    ellipse is longest there). Summed over the burned area this is the direction physics says the area as a
    whole should lean — including terrain and fuel that change across it, which the ignition cell can't see.
    """
    ros = env.fire.ros[:, mask]  # [n_dirs, n_cells]
    e, n = bearing_to_vector(NEIGHBOR_BEARINGS[: ros.shape[0]])
    return vector_bearing(float((ros * e[:, None]).sum()), float((ros * n[:, None]).sum()))


# ------------------------------------------------------------------ probe episode
@dataclass
class Probe:
    """Everything A1/A3 need from one episode, logged every physics minute."""

    first_drop_min: float | None = None
    first_crew_work_min: float | None = None
    edge_min: float | None = None
    out_min: float | None = None
    burned_ha_at: dict = field(default_factory=dict)  # minute → ha (all fires)
    lean_at: dict = field(default_factory=dict)  # minute → {bearing, dist_m, ros_bearing, cells}
    wind_vec_sum: np.ndarray = field(
        default_factory=lambda: np.zeros(2)
    )  # Σ blows-to unit vectors (time-weighted)
    wind_at: dict = field(default_factory=dict)  # minute → time-weighted mean blows-to bearing up to then


class ProbeEnv(WildfireEnv):
    """WildfireEnv that logs A1/A3 quantities every physics minute. Same physics, same random draws."""

    def _setup_world(self, window, sc) -> None:
        super()._setup_world(window, sc)
        self.probe = Probe()

    def _physics_minute(self) -> bool:
        heli_before = [u.water_L for u in self.units if isinstance(u, Helicopter)]
        done = super()._physics_minute()
        p, t = self.probe, self.t
        e, n = bearing_to_vector(self.wind_from + 180.0)
        p.wind_vec_sum += (e, n)
        heli_after = [u.water_L for u in self.units if isinstance(u, Helicopter)]
        if p.first_drop_min is None and any(
            a < b - 1e-6 for a, b in zip(heli_after, heli_before, strict=True)
        ):
            # a bucket emptied this minute (fills only ever increase water_L)
            p.first_drop_min = t
        if p.first_crew_work_min is None and any(
            isinstance(u, Crew) and u.status == UnitStatus.WORKING for u in self.units
        ):
            p.first_crew_work_min = t
        state = self.fire.state
        if p.edge_min is None:
            ring = np.concatenate([state[0], state[-1], state[:, 0], state[:, -1]])
            if np.isin(ring, [BURNING, BURNED]).any():
                p.edge_min = t
        if done and p.out_min is None:
            p.out_min = t
        if t in SNAPSHOT_MIN:
            self._snapshot(t)
        return done

    def _snapshot(self, t: int) -> None:
        p, state = self.probe, self.fire.state
        p.burned_ha_at[t] = float(np.isin(state, [BURNING, BURNED]).sum() * CELL_AREA_HA)
        rc = tuple(int(v) for v in self.scenario.ignitions[0])
        mask = main_component(state, rc)
        bearing, dist = lean(mask, rc)
        p.lean_at[t] = {
            "bearing": bearing,
            "dist_m": dist,
            "cells": int(mask.sum()),
            "ros_bearing": ros_head_bearing(self, mask) if mask.any() else float("nan"),
        }
        p.wind_at[t] = vector_bearing(*p.wind_vec_sum)

    def finish(self) -> None:
        """Fill the snapshots an early-ending episode never reached (the fire is out: nothing changes)."""
        for t in SNAPSHOT_MIN:
            if t not in self.probe.burned_ha_at:
                self._snapshot(t)


def run_probe(spec: dict, policy_name: str) -> dict:
    """Play one frozen-set scenario with a baseline; return a flat row of A1/A3 measurements."""
    from src.baselines.simple import POLICIES
    from src.config import load_config
    from src.env.scenario import MAPS_DIR, tile_split
    from src.mapprep.tilemap import TileMap

    cfg = load_config()
    split = tile_split(TileMap.load(MAPS_DIR / spec["tile"]), cfg)
    env = ProbeEnv(split=split, map_source="tiles")
    policy = POLICIES[policy_name]
    rng = np.random.default_rng(spec["sim_seed"])
    obs, info = env.reset(seed=spec["sim_seed"], options={"spec": spec})
    rc = tuple(int(v) for v in env.scenario.ignitions[0])
    factors_cell = wind_slope_factors(env, rc, radius=0)
    factors_box = wind_slope_factors(env, rc, radius=3)  # 7×7 cells = 210 m: less DEM noise
    done = False
    while not done:
        obs, _, terminated, truncated, info = env.step(policy(obs, env.action_masks(), env.fleet, rng))
        done = terminated or truncated
    env.finish()
    p = env.probe
    row = {
        "scenario": spec["id"],
        "tile": spec["tile"],
        "split": split,
        "policy": policy_name,
        "moisture": spec["moisture"],
        "wind_mps": float(spec["wind"]["speed"]),
        "wind_from_deg": float(spec["wind"]["dir_deg"]),
        "wind_shift_min": spec["wind_shift"]["t_min"] if spec.get("wind_shift") else None,
        "n_ignitions": len(spec["ignitions"]),
        "start_hour": float(spec["start_hour"]),
        "alarm_min": float(spec["alarm_delay_min"]),
        "fire_out": bool(info["fire_out"]),
        "out_min": p.out_min,
        "edge_min": p.edge_min,
        "first_drop_min": p.first_drop_min,
        "first_crew_work_min": p.first_crew_work_min,
        "value_lost": float(info["value_lost"]),
        "burned_ha": float(info["burned_ha"]),
        "crews_caught": int(info["crews_caught"]),
        "phi_w": factors_cell["phi_w"],
        "phi_s": factors_cell["phi_s"],
        "upslope_deg": factors_cell["upslope_deg"],
        "tan_slope": factors_cell["tan_slope"],
        "phi_w_box": factors_box["phi_w"],
        "phi_s_box": factors_box["phi_s"],
        "upslope_box_deg": factors_box["upslope_deg"],
        "tan_slope_box": factors_box["tan_slope"],
    }
    for t in SNAPSHOT_MIN:
        hours = t // 60
        row[f"burned_ha_{hours}h"] = p.burned_ha_at[t]
        lean_t = p.lean_at[t]
        row[f"lean_{hours}h_deg"] = lean_t["bearing"]
        row[f"lean_{hours}h_m"] = lean_t["dist_m"]
        row[f"lean_{hours}h_cells"] = lean_t["cells"]
        row[f"ros_head_{hours}h_deg"] = lean_t["ros_bearing"]
        row[f"downwind_{hours}h_deg"] = p.wind_at[t]
    return row


# ------------------------------------------------------------------ A2: why is a cell inside the perimeter not burned?
ISLAND_REASONS = [
    # code, label, colour (matplotlib)
    (0, "outside the fire perimeter", "#f2f2f2"),
    (1, "burned", "#3a3a3a"),
    (2, "burning: still flaming", "#ff6a00"),
    (3, "burning: smouldering, kept alive by an unburned/wet neighbour (D2/D1)", "#b03a00"),
    (4, "unburned village (FM8, slow)", "#c9a2ff"),
    (5, "unburned fuel: front not arrived yet", "#9fd36b"),
    (6, "wet (water drop / hose)", "#3d8bfd"),
    (7, "firebreak (crew line)", "#8b5a2b"),
    (8, "non-fuel (road, rock, water, bare)", "#9aa4ad"),
]


def island_reasons(
    state: np.ndarray, ignite_min: np.ndarray, t: int, fuel_category: np.ndarray, burn_minutes: dict
) -> tuple[np.ndarray, np.ndarray]:
    """Reason code per cell (ISLAND_REASONS) and the perimeter mask, from the fire state at minute t.

    Perimeter: burning/burned cells, closed with a 2-cell structuring element (bridges 1–3-cell gaps) and
    holes filled. Why closing first: an island open to the outside on one side is still "inside" to the eye.
    `ignite_min` = minute each cell first became BURNING (−1 = never), from the episode frames.
    """
    affected = np.isin(state, [BURNING, BURNED])
    closed = ndimage.binary_closing(affected, structure=np.ones((3, 3)), iterations=2)
    perimeter = ndimage.binary_fill_holes(closed | affected)
    codes = np.zeros(state.shape, dtype=np.int8)
    codes[perimeter & (state == BURNED)] = 1
    burning = perimeter & (state == BURNING)
    flaming_left = np.zeros(state.shape, dtype=bool)
    for category, minutes in burn_minutes.items():
        cat = fuel_category == category
        flaming_left |= cat & (t - ignite_min < minutes)
    codes[burning & flaming_left] = 2
    codes[burning & ~flaming_left] = 3
    unburned = perimeter & (state == UNBURNED)
    codes[unburned & (fuel_category == "village")] = 4
    codes[unburned & (fuel_category != "village")] = 5
    codes[perimeter & (state == WET)] = 6
    codes[perimeter & (state == FIREBREAK)] = 7
    codes[perimeter & (state == NONFUEL)] = 8
    return codes, perimeter


def replay_states(frames: list[dict], nonfuel: np.ndarray, t_end: int) -> tuple[np.ndarray, np.ndarray]:
    """Fire state at minute t_end and the ignition minute of every cell, rebuilt from an episode's sparse diffs."""
    from src.contract import CELL_STATE_NAMES

    code = {name: i for i, name in enumerate(CELL_STATE_NAMES)}
    state = np.where(nonfuel, NONFUEL, UNBURNED).astype(np.uint8).ravel()
    ignite = np.full(state.size, -1, dtype=np.int32)
    for frame in frames:
        if frame["t"] > t_end:
            break
        for idx, name in frame["fire"]:
            state[idx] = code[name]
            if code[name] == BURNING and ignite[idx] < 0:
                ignite[idx] = frame["t"]
    return state.reshape(MAP_CELLS, MAP_CELLS), ignite.reshape(MAP_CELLS, MAP_CELLS)
