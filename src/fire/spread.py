"""FireGrid: the cellular fire-spread engine (PROJECT.md §5.2–5.3).

Each physics minute (split into sub-steps, see 3):
1. Spread = deterministic arrival-time accumulator (team decision 2026-10-14, "Fix A").
   Every UNBURNED cell keeps one progress value per incoming direction k (8 per cell, in [0, 1)).
   On each sub-step of length dt, every burning neighbour k advances ITS OWN front towards the cell:
       edge_progress[k] += ROS_k · dt / d_k      (d_k = 30 m or 42.4 m, ROS_k = speed into this cell)
   and the cell ignites when the largest of them reaches 1 — "max over neighbours" (`progress`).
   So the front needs exactly d / ROS minutes to cross from one cell to the next — the Rothermel speed —
   which is the minimum-travel-time model (Finney 2002) on the 8-neighbour grid. "Each neighbour runs
   its own clock; the first one to finish lights the cell."
   Why not a sum or a probability: the old rule p = 1 − exp(−Σ ROS·dt/d) added the pushes of 3+ burning
   neighbours of a flat front and let ignitions fill in sideways, so fronts ran 4× too fast with no wind
   and backing fire 4–5× too fast (audit 2026-10-14, §5 item 4).
   Why one value per direction (proposed 2026-10-14): with a single shared progress value, a slow
   diagonal push banked progress that a later straight push then "finished", so off-axis cells lit
   earlier than any real path allows (point fires came out ~29 % too big). Separate fronts fix that.
   Known limit of any 8-neighbour grid: heads running ~22.5° off a grid axis are up to ~7.6 % slow and
   a no-wind fire is an octagon (area 2√2/π ≈ 0.90 of the circle). The per-cell noise hides most of it.
   Progress persists across steps (also while the wind changes). WET, FIREBREAK and NONFUEL cells never
   accumulate; wetting a cell resets its progress to 0.
   "Lead": a cell usually reaches progress 1 part-way through a sub-step. The overshoot is the time it
   has already been burning when the sub-step ends; its neighbours get that head start on its first
   sub-step as a source, so discrete sub-steps don't slow the front down.
2. Randomness: a per-cell lognormal ROS factor (σ = spread.ros_noise_sigma, median 1, drawn once per
   episode from the episode's Generator) — without it fronts are perfect octagons and episodes look alike.
   Spotting (6) stays random.
3. Sub-steps: n = clamp(ceil(max ROS near the fire · 1 min / (max_courant · 30 m)), 1, max_substeps),
   where "near" = within `active_radius_cells` of a burning cell. With the 120 m/min ROS cap and
   max_courant 1.0 this needs at most 4 sub-steps. Why 1.0 is enough: the lead carry-over makes the
   accumulator exact as long as a front moves ≤ 1 cell per sub-step (measured 2026-10-15, see §16).
4. Burn-out (D2, amended 2026-10-14): a BURNING cell becomes BURNED when
       its flaming time is over (grass 2, shrub 8, forest 20, village 30 min, §5.8)
       AND it has no UNBURNED neighbour left that its front is still advancing into (ROS > 0)
       AND no WET neighbour (it smoulders until the water dries, then spreads again),
   or, at the latest, `max_edge_burn_min` minutes after its flaming time (safety cap).
   Why: with an accumulator a neighbour only ignites if its source keeps burning d/ROS minutes, so a
   cell on the edge of the fire must keep burning until its slow (backing, village, grass→forest) fronts
   arrive — otherwise those fronts stall. A cell in the interior (all neighbours burning, burned, wet,
   cut or non-fuel) has nothing left to light and goes out after its flaming time, so fires can end.
   A WET neighbour DOES keep a cell burning (smouldering, team D1 2026-10-15): water delays a fire by about
   (wet time left + d/ROS), it does not stop it. Only FIREBREAK cells (crews' LINE) stop it for good.
5. WET cells count down and return to UNBURNED.
6. Spotting: under strong wind, burning shrub/forest/village cells can throw embers 2–5 cells
   downwind (this can jump firebreaks); crown-fire cells throw them `crown.spot_multiplier` × as often.
Only the bounding box around the fire is computed, which keeps the step fast.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from scipy.ndimage import maximum_filter

from src.contract import CELL_SIZE_M, CellState
from src.fire.terrain import NEIGHBOR_DIST_CELLS, NEIGHBORS, bearing_to_vector

# The 8 neighbour offsets and distances as arrays, so the spread step can handle all directions at once.
_DR, _DC = np.array(NEIGHBORS).T
_DIST_M = NEIGHBOR_DIST_CELLS * CELL_SIZE_M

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
        extinguish_L: np.ndarray | None = None,
    ):
        """`extinguish_L`: effective litres that put out a burning cell (D4); None = any water does."""
        self.h, self.w = burnable.shape
        self.cfg = fire_cfg
        self.rng = rng
        self.state = np.where(burnable, UNBURNED, NONFUEL).astype(np.uint8)
        self.burn_minutes = burn_minutes.astype(np.float32)  # flaming time per cell
        self.spot_source = spot_source.astype(bool)  # fuel categories that can throw embers
        self.burn_age = np.zeros((self.h, self.w), dtype=np.float32)  # minutes since the cell ignited
        self.wet_left = np.zeros((self.h, self.w), dtype=np.float32)
        self.extinguish_L = (
            np.zeros((self.h, self.w), dtype=np.float32)
            if extinguish_L is None
            else extinguish_L.astype(np.float32)
        )
        self.water_applied = np.zeros(
            (self.h, self.w), dtype=np.float32
        )  # effective litres on a burning cell
        self.edge_progress = np.zeros((8, self.h, self.w), dtype=np.float32)  # per incoming direction, 0..1
        self.lead = np.zeros((self.h, self.w), dtype=np.float32)  # minutes already burning when lit
        self.ros = np.zeros((8, self.h, self.w), dtype=np.float32)
        self.crown = np.zeros((self.h, self.w), dtype=bool)  # crown-fire proxy active (debug, spotting)
        self.wind_speed_mps = 0.0
        self.wind_from_deg = 0.0
        # Per-cell ROS factor, lognormal with median 1, drawn once per episode (seeded).
        sigma = float(fire_cfg["spread"].get("ros_noise_sigma", 0.0))
        self.ros_factor = (
            np.exp(sigma * rng.standard_normal((self.h, self.w))).astype(np.float32)
            if sigma > 0
            else np.ones((self.h, self.w), dtype=np.float32)
        )

    # ------------------------------------------------------------ inputs from outside
    def set_conditions(
        self,
        ros: np.ndarray,
        wind_speed_mps: float,
        wind_from_deg: float,
        crown: np.ndarray | None = None,
    ) -> None:
        """Install a new directional ROS field (after a wind or moisture change).

        Applies the per-cell noise factor and re-applies the ROS cap (noise may push a cell above it).
        """
        cap = self.cfg["caps"]["max_ros_m_min"]
        self.ros = np.minimum(ros * self.ros_factor[None], cap).astype(np.float32)
        self.crown = np.zeros((self.h, self.w), dtype=bool) if crown is None else crown.astype(bool)
        self.wind_speed_mps = wind_speed_mps
        self.wind_from_deg = wind_from_deg

    @property
    def progress(self) -> np.ndarray:
        """Arrival progress per cell, 0..1 = the most advanced of the 8 incoming fronts (for tests/debug)."""
        return self.edge_progress.max(axis=0)

    def _reset_progress(self, rows, cols) -> None:
        """Forget all incoming fronts of these cells (ignited, wetted or cut)."""
        self.edge_progress[:, rows, cols] = 0.0

    def ignite(self, rows: np.ndarray, cols: np.ndarray) -> np.ndarray:
        """Set UNBURNED cells to BURNING; returns the flat indices that actually ignited."""
        rows, cols = np.atleast_1d(rows), np.atleast_1d(cols)
        ok = self.state[rows, cols] == UNBURNED
        rows, cols = rows[ok], cols[ok]
        self.state[rows, cols] = BURNING
        self.burn_age[rows, cols] = 0.0
        self.water_applied[rows, cols] = 0.0
        self._reset_progress(rows, cols)
        self.lead[rows, cols] = 0.0
        return rows * self.w + cols

    def apply_water(
        self, row: int, col: int, minutes: float | None = None, litres: float | None = None
    ) -> bool:
        """Put water on one cell. Returns True if the cell is WET afterwards.

        UNBURNED / WET → WET (any amount pre-wets fuel). BURNING → water adds to `water_applied`
        (effective litres, D4); the cell goes out (→ WET) once that reaches its `extinguish_L`.
        `litres=None` means "enough" (old behaviour, used by fire-only tests).
        """
        state = self.state[row, col]
        wet_min = self.cfg["wet"]["duration_min"] if minutes is None else minutes
        if state == BURNING:
            if not self.cfg["wet"]["extinguish_burning"]:
                return False
            self.water_applied[row, col] += np.inf if litres is None else litres
            if self.water_applied[row, col] < self.extinguish_L[row, col]:
                return False  # not enough water yet: still burning, the water is remembered
        if state in (UNBURNED, WET, BURNING):
            self.water_applied[row, col] = 0.0
            self.state[row, col] = WET
            self.wet_left[row, col] = max(self.wet_left[row, col], wet_min)
            self.burn_age[row, col] = 0.0
            self._reset_progress(row, col)  # the front has to start over once the cell dries
            return True
        return False

    def make_firebreak(self, row: int, col: int) -> bool:
        """Remove fuel from an UNBURNED/WET cell. True if the cell became FIREBREAK."""
        if self.state[row, col] in (UNBURNED, WET):
            self.state[row, col] = FIREBREAK
            self.wet_left[row, col] = 0.0
            self._reset_progress(row, col)
            return True
        return False

    # ------------------------------------------------------------ queries
    def burning_mask(self) -> np.ndarray:
        """Boolean [H, W] of BURNING cells."""
        return self.state == BURNING

    def is_out(self) -> bool:
        """True when no cell is burning."""
        return not np.any(self.state == BURNING)

    def _fire_bbox(self, margin: int = 1) -> tuple[int, int, int, int] | None:
        """Bounding box of burning cells grown by `margin` cells (clipped), or None."""
        rows = np.flatnonzero(np.any(self.state == BURNING, axis=1))
        if rows.size == 0:
            return None
        cols = np.flatnonzero(np.any(self.state == BURNING, axis=0))
        return (
            max(rows[0] - margin, 0),
            min(rows[-1] + margin + 1, self.h),
            max(cols[0] - margin, 0),
            min(cols[-1] + margin + 1, self.w),
        )

    # ------------------------------------------------------------ physics
    def step(self, dt_min: float = 1.0) -> StepResult:
        """Advance the fire by `dt_min` minutes (one physics step)."""
        before = self.state.copy()
        spot_cells = np.empty(0, dtype=np.int64)
        if self._fire_bbox() is not None:
            n_sub = self.n_substeps(dt_min)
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

    def n_substeps(self, dt_min: float = 1.0) -> int:
        """Adaptive sub-steps: the fastest ROS near the fire may move at most max_courant cells per sub-step."""
        spread_cfg = self.cfg["spread"]
        radius = int(spread_cfg["active_radius_cells"])
        bbox = self._fire_bbox(margin=radius)
        if bbox is None:
            return 1
        r0, r1, c0, c1 = bbox
        burning = self.state[r0:r1, c0:c1] == BURNING
        active = maximum_filter(burning, size=2 * radius + 1)  # cells within `radius` of a burning cell
        max_ros = float(self.ros[:, r0:r1, c0:c1].max(axis=0)[active].max(initial=0.0))
        n = int(np.ceil(max_ros * dt_min / (spread_cfg["max_courant"] * CELL_SIZE_M)))
        return int(np.clip(n, 1, spread_cfg["max_substeps"]))

    def _spread_substep(self, r0: int, r1: int, c0: int, c1: int, dt: float) -> None:
        """One accumulator + burn-out update inside the box rows r0:r1, cols c0:c1."""
        state = self.state[r0:r1, c0:c1]  # views: writing to them writes the full arrays
        edge = self.edge_progress[:, r0:r1, c0:c1]
        lead = self.lead[r0:r1, c0:c1]
        age = self.burn_age[r0:r1, c0:c1]
        burning = state == BURNING
        h, w = burning.shape
        src_burning = np.pad(burning, 1)  # padded by 1 so a neighbour lookup never leaves the array
        src_lead = np.pad(lead, 1)
        # Speed: only UNBURNED cells touching a burning cell can receive spread, so work on that thin front
        # ring as index lists instead of on the whole box (same arithmetic, same result, ~5x fewer cells).
        near_fire = maximum_filter(burning, size=3, mode="constant", cval=False)
        ti, tj = np.nonzero(near_fire & (state == UNBURNED))  # target cells, box coordinates
        # All 8 directions at once: row k of each [8, n] array is direction k. A source at (i − dr_k, j − dc_k)
        # spreads in direction k into target (i, j).
        si = ti[None, :] - _DR[:, None] + 1  # source cells in padded coordinates
        sj = tj[None, :] - _DC[:, None] + 1
        rate = self.ros[:, r0 + ti, c0 + tj] / _DIST_M[:, None]  # progress per minute
        pushed = src_burning[si, sj] & (rate > 0)
        old = edge[:, ti, tj]
        # Rounded to float32 like the stored value, so the ignition test uses exactly what is stored.
        progress = np.where(pushed, (old + rate * (dt + src_lead[si, sj])).astype(edge.dtype), old)
        edge[:, ti, tj] = progress
        arrived = pushed & (progress >= 1.0)
        late = np.where(arrived, (progress - 1.0) / np.maximum(rate, 1e-9), -1.0)  # minutes since arrival
        overshoot = late.max(axis=0, initial=-1.0).astype(np.float32)  # earliest front wins
        # Mark the SOURCE of every target that was pushed and has not ignited yet.
        # (padded array: True = this source still pushes into an unburned cell)
        waiting_src = np.zeros((h + 2, w + 2), dtype=bool)
        waiting = pushed & ~arrived
        waiting_src[si[waiting], sj[waiting]] = True
        still_spreading = waiting_src[1:-1, 1:-1]

        ignites = overshoot >= 0.0
        new_fire = (ti[ignites], tj[ignites])
        new_lead = np.minimum(overshoot[ignites], dt)  # head start of the new cells, at most one sub-step

        lead[burning] = 0.0  # a source's head start is used once
        # A source that burns out during this sub-step still pushed for the whole sub-step (≤ 1/4 min error).
        age[burning] += dt
        flaming_over = age >= self.burn_minutes[r0:r1, c0:c1]
        capped = age >= self.burn_minutes[r0:r1, c0:c1] + self.cfg["spread"]["max_edge_burn_min"]
        # Water DELAYS a fire, it does not stop it (team D1, 2026-10-15): a cell next to a WET cell keeps
        # smouldering, so it spreads again once the water dries. Only firebreaks (and the cap) end it for good.
        # Only a WET neighbour the cell could spread into once it dries counts (ROS toward it > 0).
        wi, wj = np.nonzero(state == WET)
        wet_src = np.zeros((h + 2, w + 2), dtype=bool)
        if wi.size:
            wet_rate = self.ros[:, r0 + wi, c0 + wj]  # [8, n]: ROS from each neighbour into the wet cell
            src_i, src_j = wi[None, :] - _DR[:, None] + 1, wj[None, :] - _DC[:, None] + 1
            wet_src[src_i[wet_rate > 0], src_j[wet_rate > 0]] = True
        next_to_wet = wet_src[1:-1, 1:-1]
        keeps_burning = still_spreading | next_to_wet
        state[burning & flaming_over & (~keeps_burning | capped)] = BURNED
        state[new_fire] = BURNING
        age[new_fire] = new_lead
        lead[new_fire] = new_lead
        edge[:, new_fire[0], new_fire[1]] = 0.0

    def _spotting(self, dt_min: float) -> np.ndarray:
        """Embers: each eligible burning cell may ignite one cell 2–5 cells downwind."""
        cfg = self.cfg["spotting"]
        if not cfg["enabled"] or self.wind_speed_mps < cfg["wind_threshold_mps"]:
            return np.empty(0, dtype=np.int64)
        strength = (self.wind_speed_mps - cfg["wind_threshold_mps"]) / (
            cfg["max_wind_mps"] - cfg["wind_threshold_mps"]
        )
        p = min(strength, 1.0) * cfg["prob_per_min_at_max"] * dt_min
        # Embers come from flaming combustion: a cell past its flaming time (smouldering next to water or kept
        # alive by a slow front) throws none (physics review 2026-10-15).
        flaming = self.burn_age < self.burn_minutes
        rows, cols = np.nonzero((self.state == BURNING) & self.spot_source & flaming)
        p_cell = np.where(self.crown[rows, cols], p * self.cfg["crown"]["spot_multiplier"], p)
        throws = self.rng.random(rows.size) < p_cell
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
