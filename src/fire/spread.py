"""FireGrid: the cellular fire-spread engine (PROJECT.md §5.2–5.3).

Each physics minute:
1. Spread: an UNBURNED cell next to burning cells ignites with probability
       p = 1 − exp(−Σ_k ROS_k · Δt / d_k)
   summed over its burning neighbours k (ROS towards this cell, d_k = 30 m or 42.4 m).
   This is the spec's p = 1 − exp(−ROS·Δt/d) combined for several neighbours (independent
   chances multiply their "no ignition" probabilities). The minute is split into sub-steps
   when ROS is high so fire can cross more than one cell per minute (grass at 60 m/min).
2. Burn-out: a BURNING cell becomes BURNED after its residence time
       T = flaming time of the fuel (grass 2, shrub 8, forest 20 min, §5.8)
         + time for the front to cross the 30 m cell (30 m / mean ROS of the cell, capped).
   Why the crossing term: a real flame front keeps burning inside a 30 m cell until it has
   crossed it. Without it, a slow no-wind grass fire (1.4 m/min) would burn out in 2 min with
   only ~9 % chance of lighting each neighbour and die by chance, which real fires don't do.
3. WET cells count down and return to UNBURNED.
4. Spotting: under strong wind, burning shrub/forest cells can throw embers 2–5 cells downwind
   (this can jump firebreaks).
Only the bounding box around the fire (+1 cell) is computed, which keeps the step fast.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from src.contract import CELL_SIZE_M, CellState
from src.fire.terrain import NEIGHBOR_DIST_CELLS, NEIGHBORS, bearing_to_vector

UNBURNED, BURNING, BURNED, WET, FIREBREAK, NONFUEL = (int(s) for s in CellState)


@dataclass
class StepResult:
    """What changed during one physics minute."""

    newly_burning: np.ndarray  # flat indices of cells that ignited (spread + spotting)
    newly_burned: np.ndarray  # flat indices of cells that finished burning
    spot_cells: np.ndarray  # flat indices ignited by spotting


class FireGrid:
    """Dynamic fire state on one window. Static inputs are arrays of shape [H, W]."""

    def __init__(
        self,
        burnable: np.ndarray,
        burn_minutes: np.ndarray,
        spot_source: np.ndarray,
        fire_cfg: dict,
        rng: np.random.Generator,
    ):
        self.h, self.w = burnable.shape
        self.cfg = fire_cfg
        self.rng = rng
        self.state = np.where(burnable, UNBURNED, NONFUEL).astype(np.uint8)
        self.burn_minutes = burn_minutes.astype(np.float32)
        self.spot_source = spot_source.astype(bool)  # fuel categories that can throw embers
        self.burn_left = np.zeros((self.h, self.w), dtype=np.float32)
        self.wet_left = np.zeros((self.h, self.w), dtype=np.float32)
        self.ros = np.zeros((8, self.h, self.w), dtype=np.float32)
        self.residence = self.burn_minutes.copy()  # minutes a cell burns (set_conditions updates it)
        self.wind_speed_mps = 0.0
        self.wind_from_deg = 0.0

    # ------------------------------------------------------------ inputs from outside
    def set_conditions(self, ros: np.ndarray, wind_speed_mps: float, wind_from_deg: float) -> None:
        """Install a new directional ROS field (after a wind or moisture change)."""
        self.ros = ros
        spread_cfg = self.cfg["spread"]
        if spread_cfg["add_crossing_time"]:
            mean_ros = ros.mean(axis=0)
            crossing = CELL_SIZE_M / np.maximum(mean_ros, 1e-6)
            self.residence = self.burn_minutes + np.minimum(crossing, spread_cfg["max_crossing_min"])
        else:
            self.residence = self.burn_minutes.copy()
        self.wind_speed_mps = wind_speed_mps
        self.wind_from_deg = wind_from_deg

    def ignite(self, rows: np.ndarray, cols: np.ndarray) -> np.ndarray:
        """Set UNBURNED cells to BURNING; returns the flat indices that actually ignited."""
        rows, cols = np.atleast_1d(rows), np.atleast_1d(cols)
        ok = self.state[rows, cols] == UNBURNED
        rows, cols = rows[ok], cols[ok]
        self.state[rows, cols] = BURNING
        self.burn_left[rows, cols] = self.residence[rows, cols]
        return rows * self.w + cols

    def apply_water(self, row: int, col: int, minutes: float | None = None) -> bool:
        """Wet one cell: UNBURNED → WET, BURNING → WET (extinguished, if enabled). True if wetted."""
        state = self.state[row, col]
        wet_min = self.cfg["wet"]["duration_min"] if minutes is None else minutes
        if state == UNBURNED or state == WET or (state == BURNING and self.cfg["wet"]["extinguish_burning"]):
            self.state[row, col] = WET
            self.wet_left[row, col] = max(self.wet_left[row, col], wet_min)
            self.burn_left[row, col] = 0.0
            return True
        return False

    def make_firebreak(self, row: int, col: int) -> bool:
        """Remove fuel from an UNBURNED/WET cell. True if the cell became FIREBREAK."""
        if self.state[row, col] in (UNBURNED, WET):
            self.state[row, col] = FIREBREAK
            self.wet_left[row, col] = 0.0
            return True
        return False

    # ------------------------------------------------------------ queries
    def burning_mask(self) -> np.ndarray:
        return self.state == BURNING

    def is_out(self) -> bool:
        return not np.any(self.state == BURNING)

    def _fire_bbox(self) -> tuple[int, int, int, int] | None:
        """Bounding box of burning cells grown by one cell (clipped), or None."""
        rows = np.flatnonzero(np.any(self.state == BURNING, axis=1))
        if rows.size == 0:
            return None
        cols = np.flatnonzero(np.any(self.state == BURNING, axis=0))
        return (
            max(rows[0] - 1, 0),
            min(rows[-1] + 2, self.h),
            max(cols[0] - 1, 0),
            min(cols[-1] + 2, self.w),
        )

    # ------------------------------------------------------------ physics
    def step(self, dt_min: float = 1.0) -> StepResult:
        """Advance the fire by `dt_min` minutes (one physics step)."""
        before = self.state.copy()
        spot_cells = np.empty(0, dtype=np.int64)
        bbox = self._fire_bbox()
        if bbox is not None:
            r0, r1, c0, c1 = bbox
            n_sub = self._n_substeps(r0, r1, c0, c1, dt_min)
            for _ in range(n_sub):
                bbox = self._fire_bbox()
                if bbox is None:
                    break
                self._spread_substep(*bbox, dt_min / n_sub)
            spot_cells = self._spotting(dt_min)
        self._update_wet(dt_min)
        newly_burning = np.flatnonzero((self.state == BURNING) & (before != BURNING))
        newly_burned = np.flatnonzero((self.state == BURNED) & (before != BURNED))
        return StepResult(newly_burning, newly_burned, spot_cells)

    def _n_substeps(self, r0: int, r1: int, c0: int, c1: int, dt_min: float) -> int:
        """Sub-steps so that max ROS · Δt_sub / cell ≤ max_courant (capped)."""
        max_ros = float(self.ros[:, r0:r1, c0:c1].max(initial=0.0))
        spread_cfg = self.cfg["spread"]
        n = int(np.ceil(max_ros * dt_min / (CELL_SIZE_M * spread_cfg["max_courant"])))
        return int(np.clip(n, 1, spread_cfg["max_substeps"]))

    def _spread_substep(self, r0: int, r1: int, c0: int, c1: int, dt: float) -> None:
        """One spread + burn-out update inside the box rows r0:r1, cols c0:c1."""
        state = self.state[r0:r1, c0:c1]  # a view: writing to it writes self.state
        burning = state == BURNING
        h, w = burning.shape
        padded = np.pad(burning, 1)
        hazard = np.zeros((h, w), dtype=np.float32)  # ignition rate, 1/min
        for k, (dr, dc) in enumerate(NEIGHBORS):
            # A source at (i − dr, j − dc) spreads in direction k into target (i, j).
            source_burning = padded[1 - dr : 1 - dr + h, 1 - dc : 1 - dc + w]
            hazard += source_burning * self.ros[k, r0:r1, c0:c1] / (NEIGHBOR_DIST_CELLS[k] * CELL_SIZE_M)
        p_ignite = 1.0 - np.exp(-hazard * dt)
        new_fire = (state == UNBURNED) & (self.rng.random((h, w)) < p_ignite)

        burn_left = self.burn_left[r0:r1, c0:c1]
        burn_left[burning] -= dt
        state[burning & (burn_left <= 0)] = BURNED
        state[new_fire] = BURNING
        burn_left[new_fire] = self.residence[r0:r1, c0:c1][new_fire]

    def _spotting(self, dt_min: float) -> np.ndarray:
        """Embers: each eligible burning cell may ignite one cell 2–5 cells downwind."""
        cfg = self.cfg["spotting"]
        if not cfg["enabled"] or self.wind_speed_mps < cfg["wind_threshold_mps"]:
            return np.empty(0, dtype=np.int64)
        strength = (self.wind_speed_mps - cfg["wind_threshold_mps"]) / (
            cfg["max_wind_mps"] - cfg["wind_threshold_mps"]
        )
        p = min(strength, 1.0) * cfg["prob_per_min_at_max"] * dt_min
        rows, cols = np.nonzero((self.state == BURNING) & self.spot_source)
        throws = self.rng.random(rows.size) < p
        rows, cols = rows[throws], cols[throws]
        if rows.size == 0:
            return np.empty(0, dtype=np.int64)
        dist = self.rng.integers(cfg["min_cells"], cfg["max_cells"] + 1, size=rows.size)
        lateral = self.rng.normal(0.0, cfg["lateral_sigma_cells"], size=rows.size)
        east, north = bearing_to_vector(self.wind_from_deg + 180.0)  # downwind unit vector
        # Downwind displacement plus sideways scatter (perpendicular vector = (north, -east)).
        tr = np.rint(rows - dist * north - lateral * (-east)).astype(int)
        tc = np.rint(cols + dist * east + lateral * north).astype(int)
        inside = (tr >= 0) & (tr < self.h) & (tc >= 0) & (tc < self.w)
        return self.ignite(tr[inside], tc[inside])

    def _update_wet(self, dt_min: float) -> None:
        """WET cells dry out after k minutes and can burn again."""
        wet = self.state == WET
        if not wet.any():
            return
        self.wet_left[wet] -= dt_min
        dried = wet & (self.wet_left <= 0)
        self.state[dried] = UNBURNED
        self.wet_left[dried] = 0.0
