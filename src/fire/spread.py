"""FireGrid: the cellular fire-spread engine (PROJECT.md §5.2–5.3).

Each physics minute (split into sub-steps, see 3):
1. Spread = deterministic arrival-time accumulator (team decision 2026-10-14, "Fix A").
   Every UNBURNED cell keeps one progress value per incoming direction k (16 per cell, in [0, 1)).
   On each sub-step of length dt, every burning neighbour k advances ITS OWN front towards the cell:
       edge_progress[k] += ROS_k · dt / d_k      (d_k = 30 m, 42.4 m or 67.1 m, ROS_k = speed into this cell)
   and the cell ignites when the largest of them reaches 1 — "max over neighbours" (`progress`).
   So the front needs exactly d / ROS minutes to cross from one cell to the next — the Rothermel speed —
   which is the minimum-travel-time model (Finney 2002) on the grid. "Each neighbour runs
   its own clock; the first one to finish lights the cell."
   16 neighbours (SIM-V2 decision S2, 2026-10-18; `spread.neighbours`): the 8 grid neighbours plus the 8
   "knight" cells (2 along one axis, 1 along the other). With only 8 directions a fire must zig-zag towards
   bearings like 26.6° off its head, so those directions ran at 59–83 % of the ellipse rate and wind-driven
   fires came out 2–3× too narrow (diag_fire_direction.py, 2026-10-18). A knight move passes between two
   cells (`terrain.knight_via`); it is allowed only while both still carry fuel (UNBURNED or BURNING), so it
   never jumps a firebreak, road, river or wet strip that the grid moves could not cross. A source keeps burning
   until its knight fronts arrive too, so the burning band behind the front is thicker than with 8 neighbours.
   Known small limits (physics review 2026-10-18, accepted): wetting an in-between cell does not erase the knight
   progress already banked into the target (it resumes after the water dries); and, as in sim-v1, a road or river
   drawn as a diagonal staircase (cells touching only at corners) leaks through diagonal moves — crew lines are cut
   along rows/columns, so they are not affected.
   Why not a sum or a probability: the old rule p = 1 − exp(−Σ ROS·dt/d) added the pushes of 3+ burning
   neighbours of a flat front and let ignitions fill in sideways, so fronts ran 4× too fast with no wind
   and backing fire 4–5× too fast (audit 2026-10-14, §5 item 4).
   Why one value per direction (proposed 2026-10-14): with a single shared progress value, a slow
   diagonal push banked progress that a later straight push then "finished", so off-axis cells lit
   earlier than any real path allows (point fires came out ~29 % too big). Separate fronts fix that.
   Known limit of any grid: a no-wind fire is a polygon, not a circle (16 neighbours: a 16-gon of area
   0.972 of the circle; 8 neighbours: an octagon, 0.900), and very elongated fires (L/B > ~4) are still
   too narrow, because their widest point is less than 26.6° off the head. The per-cell noise hides some of it.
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
   or, at the latest, `max_edge_burn_min[fuel]` minutes after its flaming time (per-fuel cap, S10).
   Target-fuel smoulder rule (Phase 1b, `spread.max_front_wait_min` = X): a front counts as "still advancing"
   only if it will reach its target at most X minutes after the source's flaming time ends (source age + remaining
   progress / speed ≤ flaming time + X). A slower front is abandoned: it does not keep its source burning. So a
   cell burns at most flaming time + X, and goes out as soon as none of its fronts can make that deadline,
   instead of up to 6 h next to a slow village or a backing front into forest. null = off (every front waits).
   Why: with an accumulator a neighbour only ignites if its source keeps burning d/ROS minutes, so a
   cell on the edge of the fire must keep burning until its slow (backing, village, grass→forest) fronts
   arrive — otherwise those fronts stall. A cell in the interior (all neighbours burning, burned, wet,
   cut or non-fuel) has nothing left to light and goes out after its flaming time, so fires can end.
   A WET neighbour can keep a cell burning (smouldering, team D1 2026-10-15): water delays a fire by about
   (wet time left + d/ROS). Since D183 only for as long as the source's fuel can smoulder: it keeps burning for the wet
   cell only if it can still reach it (wet time left + d/ROS) within its flaming time + `wet.smoulder_allowance_min`
   of its fuel (grass 10, shrub 30, forest 60, village 60 min 🔴); otherwise it burns out and the water holds. So a
   wet band holds a grass or shrub fire and only delays a forest fire. FIREBREAK cells (crews' LINE) stop it for good.
   Per-fuel cap (SIM-V2 decision S10, 2026-10-18): grass may smoulder on far less long than forest or a
   village, so a grass fire that reaches a slow village goes out instead of "burning" around it for hours.
5. WET cells count down and return to UNBURNED. How long a cell stays wet depends on the water (D184):
   `wet.duration_min` × min(1, effective litres / `wet.full_wet_L`), so a 350 L effective drop wets for 90 min and a
   200 L spray minute for about 51; more water on a wet cell adds to the time left, up to `duration_min`.
6. Spotting: under strong wind, burning shrub/forest/village cells can throw embers 2–5 cells
   downwind (this can jump firebreaks); crown-fire cells throw them `crown.spot_multiplier` × as often.
Only the bounding box around the fire is computed, which keeps the step fast. The accumulator part of a sub-step
(`_front_numpy`) also exists as a compiled loop (src/accel.py, D86, optional): same arithmetic, identical results.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from scipy.ndimage import maximum_filter

from src import accel
from src.contract import CELL_SIZE_M, CellState
from src.fire.terrain import bearing_to_vector, neighbourhood

PAD = 2  # knight sources are up to 2 cells away, so neighbour lookups use arrays padded by 2


def _padded(a: np.ndarray) -> np.ndarray:
    """`a` surrounded by PAD cells of zeros/False (same as np.pad(a, PAD), without its per-call overhead)."""
    out = np.zeros((a.shape[0] + 2 * PAD, a.shape[1] + 2 * PAD), dtype=a.dtype)
    out[PAD:-PAD, PAD:-PAD] = a
    return out


def _near(padded: np.ndarray, h: int, w: int, r: int) -> np.ndarray:
    """[h, w] True where a True cell of `padded` (an [h, w] array padded by PAD) is within r cells (r ≤ PAD), in rows
    and columns — the same as maximum_filter(size=2r+1), done as a few shifted ORs (faster for these small boxes)."""
    cols = padded[:, PAD - r : PAD - r + w].copy()
    for d in range(PAD - r + 1, PAD + r + 1):
        cols |= padded[:, d : d + w]
    out = cols[PAD - r : PAD - r + h].copy()
    for d in range(PAD - r + 1, PAD + r + 1):
        out |= cols[d : d + h]
    return out


UNBURNED, BURNING, BURNED, WET, FIREBREAK, NONFUEL = (int(s) for s in CellState)


@dataclass
class StepResult:
    """What changed during one physics minute."""

    newly_burning: np.ndarray  # flat indices of cells that ignited (spread + spotting)
    newly_burned: np.ndarray  # flat indices of cells that finished burning
    spot_cells: np.ndarray  # flat indices ignited by spotting


_DIRECTION_TABLES: dict[tuple[int, int], np.ndarray] = {}  # see FireGrid.direction_table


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
        *,
        edge_burn_cap: np.ndarray,
        smoulder_min: np.ndarray | None = None,
    ):
        """`extinguish_L`: effective litres that put out a burning cell (D4); None = any water does.
        `edge_burn_cap`: per cell, minutes it may keep burning past its flaming time to feed a slow front (S10,
        `RosTable.max_edge_burn[fuel]`).
        `smoulder_min`: per cell, minutes past its flaming time it may smoulder for a WET neighbour (D183, the env builds it
        from `wet.smoulder_allowance_min` by fuel category); None = the flat `spread.max_front_wait_min` (before D183)."""
        self.h, self.w = burnable.shape
        self.cfg = fire_cfg
        self.rng = rng
        # Spread directions (8 or 16, `spread.neighbours`) as arrays, so the spread step handles all at once.
        offsets, _, dist_cells, self.via = neighbourhood(int(fire_cfg["spread"]["neighbours"]))
        self.n_dirs = len(offsets)
        self.dr, self.dc = offsets[:, 0], offsets[:, 1]
        self.dist_m = dist_cells * CELL_SIZE_M
        self.edge_burn_cap = np.asarray(edge_burn_cap, dtype=np.float32)
        wait = fire_cfg["spread"].get(
            "max_front_wait_min"
        )  # None = off (every front waits, sim-v1 / Phase 1)
        self.max_front_wait_min = None if wait is None else float(wait)
        self._wet_smoulder_min = None if smoulder_min is None else np.asarray(smoulder_min, dtype=np.float32)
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
        # Batch 1 (D135): cells put out by water. They are BURNED for good (fuel used up); the mask tells them apart
        # from cells that burned out, and `extinguish_log` lists (row, col, unit id) since the env last read it.
        self.extinguished = np.zeros((self.h, self.w), dtype=bool)
        self.extinguish_log: list[tuple[int, int, str | None]] = []
        # Spread multiplier into a drying WET cell (0 = still fully wet, 1 = dry), set at the start of each step.
        self.wet_fade = np.zeros((self.h, self.w), dtype=np.float32)
        self.edge_progress = np.zeros(
            (self.n_dirs, self.h, self.w), dtype=np.float32
        )  # per incoming direction
        self.lead = np.zeros((self.h, self.w), dtype=np.float32)  # minutes already burning when lit
        self.ros = np.zeros((self.n_dirs, self.h, self.w), dtype=np.float32)
        self.max_ros = np.zeros(
            (self.h, self.w), dtype=np.float32
        )  # fastest direction per cell (sub-step count)
        self.crown = np.zeros((self.h, self.w), dtype=bool)  # crown-fire proxy active (debug, spotting)
        self.flaming_heat: np.ndarray | None = None  # kJ/m² per cell (D139); set with the conditions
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
        flaming_heat: np.ndarray | None = None,
    ) -> None:
        """Install a new directional ROS field (after a wind or moisture change).

        Applies the per-cell noise factor and re-applies the ROS cap (noise may push a cell above it).
        `flaming_heat` (kJ/m² per cell, `RosTable.flaming_heat`) feeds the fireline intensity; without it flame lengths
        read 0, as in the small fire tests that do not involve units.
        """
        self.flaming_heat = None if flaming_heat is None else flaming_heat.astype(np.float32)
        cap = self.cfg["caps"]["max_ros_m_min"]
        self.ros = np.minimum(ros * self.ros_factor[None], cap).astype(np.float32)
        self.max_ros = self.ros.max(
            axis=0
        )  # kept here: the field changes only with wind/moisture, not each step
        self.crown = np.zeros((self.h, self.w), dtype=bool) if crown is None else crown.astype(bool)
        self.wind_speed_mps = wind_speed_mps
        self.wind_from_deg = wind_from_deg

    def direction_table(self, reach: int) -> np.ndarray:
        """For every whole-cell offset (dr, dc) up to `reach`, the spread direction pointing most along it: the index k
        with the largest cosine. Worked out once per process: it is the same sum every minute, per cell, otherwise."""
        key = (self.n_dirs, reach)
        if key not in _DIRECTION_TABLES:
            span = np.arange(-reach, reach + 1, dtype=float)
            vr, vc = np.meshgrid(span, span, indexing="ij")
            dr, dc = self.dr.astype(float), self.dc.astype(float)
            cos = (vr[..., None] * dr + vc[..., None] * dc) / np.hypot(dr, dc)
            _DIRECTION_TABLES[key] = np.argmax(cos, axis=-1).astype(np.int8)
        return _DIRECTION_TABLES[key]

    # ------------------------------------------------------------ how hot the front is (D139)
    def fireline_intensity(self, rows: np.ndarray, cols: np.ndarray) -> np.ndarray:
        """Byram's fireline intensity I = H·w·R in kW/m at these BURNING cells.

        H·w is the heat released per m² by the flaming front (`flaming_heat`). R is the speed at which this cell's front
        is really moving: the fastest of its directions towards a neighbour that can still ignite, so a head cell gets
        the head rate and a flank cell the flank rate. A cell with no such neighbour is behind the front, and gets its
        slowest (backing) rate. Only the unit scripts read this; it does not change how the fire spreads.
        """
        if self.flaming_heat is None or rows.size == 0:
            return np.zeros(rows.size, dtype=np.float32)
        front = np.full(rows.size, -1.0, dtype=np.float32)
        can_ignite = (self.state == UNBURNED) | (self.state == WET)
        for k in range(self.n_dirs):
            rr, cc = rows + self.dr[k], cols + self.dc[k]
            inside = (rr >= 0) & (rr < self.h) & (cc >= 0) & (cc < self.w)
            ahead = np.zeros(rows.size, dtype=bool)
            ahead[inside] = can_ignite[rr[inside], cc[inside]]
            front = np.where(ahead, np.maximum(front, self.ros[k, rows, cols]), front)
        front = np.where(front < 0.0, self.ros[:, rows, cols].min(axis=0), front)
        return self.flaming_heat[rows, cols] * front / 60.0

    def flame_length_m(self) -> np.ndarray:
        """Flame length in metres per cell [H, W] (Byram 1959: L = a·I^b); 0 where nothing burns."""
        out = np.zeros((self.h, self.w), dtype=np.float32)
        rows, cols = np.nonzero(self.state == BURNING)
        cfg = self.cfg["fireline"]
        out[rows, cols] = (
            cfg["byram_coefficient"] * self.fireline_intensity(rows, cols) ** cfg["byram_exponent"]
        )
        return out

    @property
    def progress(self) -> np.ndarray:
        """Arrival progress per cell, 0..1 = the most advanced of the incoming fronts (for tests/debug)."""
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
        self,
        row: int,
        col: int,
        minutes: float | None = None,
        litres: float | None = None,
        by: str | None = None,
    ) -> bool:
        """Put water on one cell. Returns True if the water changed the cell (wetted it or put it out).

        UNBURNED / WET → WET for `_wet_minutes(litres)` more minutes, at most `wet.duration_min` in all (D184; `minutes`
        given = at least that long, the old rule, for fire-only tests). BURNING → water adds to
        `water_applied` (effective litres, D4); once that reaches the cell's `extinguish_L` the cell is PUT OUT: it
        becomes BURNED for good (its fuel counts as used up, it can never ignite again, Batch 1 / D135) and is logged
        in `extinguished` / `extinguish_log` (with the unit id `by`). `litres=None` means "enough" (fire-only tests).
        """
        state = self.state[row, col]
        if state == BURNING:
            if not self.cfg["wet"]["extinguish_burning"]:
                return False
            self.water_applied[row, col] += np.inf if litres is None else litres
            if self.water_applied[row, col] < self.extinguish_L[row, col]:
                return False  # not enough water yet: still burning, the water is remembered
            self.water_applied[row, col] = 0.0
            self.state[row, col] = BURNED
            self.extinguished[row, col] = True
            self.extinguish_log.append((int(row), int(col), by))
            return True
        if state in (UNBURNED, WET):
            self.state[row, col] = WET
            if minutes is not None:
                self.wet_left[row, col] = max(self.wet_left[row, col], minutes)
            else:  # D184: the water adds wet time; repeated sprays add up to the full duration
                full = float(self.cfg["wet"]["duration_min"])
                self.wet_left[row, col] = min(full, self.wet_left[row, col] + self._wet_minutes(litres))
            self._reset_progress(row, col)  # the front has to start over once the cell dries
            return True
        return False

    def _wet_minutes(self, litres: float | None) -> float:
        """Minutes of wet time these effective litres give an unburned cell (D184): `duration_min` ×
        min(1, litres / `full_wet_L`). None ("enough", fire-only tests) = the full duration."""
        wet = self.cfg["wet"]
        if litres is None:
            return float(wet["duration_min"])
        return float(wet["duration_min"]) * min(1.0, float(litres) / float(wet["full_wet_L"]))

    def take_extinguished(self) -> list[tuple[int, int, str | None]]:
        """The cells put out since the last call, as (row, col, unit id); clears the log (the env reads it each minute)."""
        out, self.extinguish_log = self.extinguish_log, []
        return out

    def make_firebreak(self, row: int, col: int) -> bool:
        """Remove fuel from an UNBURNED/WET cell. True if the cell became FIREBREAK."""
        if self.state[row, col] in (UNBURNED, WET):
            self.state[row, col] = FIREBREAK
            self.wet_left[row, col] = 0.0
            self._reset_progress(row, col)
            return True
        return False

    # ------------------------------------------------------------ queries
    def is_out(self) -> bool:
        """True when no cell is burning."""
        return not np.any(self.state == BURNING)

    def _fire_bbox(self, margin: int | None = None) -> tuple[int, int, int, int] | None:
        """Bounding box of burning cells grown by `margin` cells (clipped), or None.

        Default margin = how far one spread move reaches: 1 cell with 8 directions, 2 with the knight moves (a
        smaller box would silently drop the knight targets just outside it and slow a fire running along a knight
        bearing to about half its speed — found and fixed 2026-10-18)."""
        if margin is None:
            margin = PAD if self.n_dirs > 8 else 1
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
        self._update_fade()
        bbox = self._fire_bbox()
        if bbox is not None:
            n_sub = self.n_substeps(dt_min)
            for i in range(n_sub):
                if i > 0:  # the fire box grows (or the fire ends) between sub-steps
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
        if radius <= PAD:  # cells within `radius` of a burning cell
            active = _near(_padded(burning), *burning.shape, radius)
        else:
            active = maximum_filter(burning, size=2 * radius + 1)
        max_ros = float(self.max_ros[r0:r1, c0:c1][active].max(initial=0.0))
        n = int(np.ceil(max_ros * dt_min / (spread_cfg["max_courant"] * CELL_SIZE_M)))
        return int(np.clip(n, 1, spread_cfg["max_substeps"]))

    def _spread_substep(self, r0: int, r1: int, c0: int, c1: int, dt: float) -> None:
        """One accumulator + burn-out update inside the box rows r0:r1, cols c0:c1."""
        burning = self.state[r0:r1, c0:c1] == BURNING  # at the start of the sub-step
        if accel.enabled():  # the same accumulator as _front_numpy, as one compiled loop (D86)
            wait = self.max_front_wait_min
            overshoot, still_spreading = accel.front_update(
                self.state, self.edge_progress, self.ros, self.lead, self.burn_age, self.burn_minutes, self.dist_m,
                self.dr, self.dc, self.via, r0, r1, c0, c1, dt, -1.0 if wait is None else wait, wait is not None,
                self.wet_fade,
            )  # fmt: skip
            new_fire = np.nonzero(overshoot >= 0.0)
            # head start of the new cells, at most one sub-step
            new_lead = np.minimum(overshoot[new_fire], dt)
        else:
            new_fire, new_lead, still_spreading = self._front_numpy(r0, r1, c0, c1, dt)
        self._burn_out(r0, r1, c0, c1, dt, burning, still_spreading, new_fire, new_lead)

    def _front_numpy(self, r0: int, r1: int, c0: int, c1: int, dt: float):
        """Accumulator step (module docstring, 1): advance every front, find the cells that ignite this sub-step.

        Returns (new_fire = (rows, cols) in box coordinates, new_lead = their head start, still_spreading = [h, w]
        sources that keep burning for a front still on its way). Writes edge_progress in place.
        """
        state = self.state[r0:r1, c0:c1]
        lead = self.lead[r0:r1, c0:c1]
        age = self.burn_age[r0:r1, c0:c1]
        burning = state == BURNING
        h, w = burning.shape
        # Padded by PAD = 2 so a neighbour lookup (up to 2 cells away for knight moves) never leaves the array.
        src_burning = _padded(burning)
        src_lead = _padded(lead)
        # Speed: only UNBURNED cells within reach of a burning cell can receive spread, so work on that thin front
        # ring as index lists instead of on the whole box (same arithmetic, same result, several times fewer cells).
        near_fire = _near(src_burning, h, w, PAD if self.n_dirs > 8 else 1)
        # Targets: UNBURNED cells, plus WET cells in the last part of their drying time (D135: spread into them fades
        # in from 0 to the full rate as they dry; a fully wet cell receives nothing).
        fade = self.wet_fade[r0:r1, c0:c1]
        ti, tj = np.nonzero(near_fire & ((state == UNBURNED) | ((state == WET) & (fade > 0))))
        # Every (direction k, target) pair: a source at (i - dr_k, j - dc_k) spreads in direction k into target
        # (i, j). Only ~1 pair in 4 has a burning source, so keep just those "active" pairs (kp, tp) and do all the
        # arithmetic on them: same numbers as computing all pairs, about half the work.
        # Cells are addressed by FLAT indices (row * width + col) into contiguous arrays: one integer per lookup is
        # much faster in NumPy than row/col fancy indexing on a box view, and gives exactly the same values.
        pw = w + 2 * PAD  # width of the padded box
        step = self.dr * pw + self.dc  # flat offset source → target, per direction
        target_pad = (ti + PAD) * pw + (tj + PAD)  # targets in the padded box
        src_all = target_pad[None, :] - step[:, None]  # [n_dirs, n] sources in the padded box
        kp, tp = np.nonzero(src_burning.ravel()[src_all])
        src = src_all[kp, tp]  # the burning source of each active pair
        hw = self.h * self.w
        cell = (
            kp * hw + (r0 + ti[tp]) * self.w + (c0 + tj[tp])
        )  # (direction, target) in the full [n_dirs, H, W]
        rate = self.ros.ravel()[cell] / self.dist_m[kp]  # progress per minute
        # × 1 into an UNBURNED cell, × the fade (0..1) into a drying WET cell (same order of operations as accel.py)
        mult = np.where(state[ti, tj] == WET, fade[ti, tj], 1.0)
        rate = rate * mult[tp]
        pushed = rate > 0
        # np.nonzero lists the pairs direction by direction, so the knight pairs (k >= 8) are one block at the end.
        knight = slice(int(np.searchsorted(kp, 8)), kp.size)
        if knight.start < kp.size:
            # A knight move passes between two cells; it is allowed only while both still carry fuel (S2).
            fuel_left = _padded((state == UNBURNED) | burning).ravel()
            via = self.via[kp[knight]]  # [n_knight, 2 via cells, (d_row, d_col)], offsets from the source
            via1 = src[knight] + via[:, 0, 0] * pw + via[:, 0, 1]
            via2 = src[knight] + via[:, 1, 0] * pw + via[:, 1, 1]
            pushed[knight] &= fuel_left[via1] & fuel_left[via2]
        edge_flat = self.edge_progress.reshape(
            -1
        )  # a view: edge_progress is created contiguous and never replaced
        old = edge_flat[cell]
        # Rounded to float32 like the stored value, so the ignition test uses exactly what is stored.
        progress = np.where(pushed, (old + rate * (dt + src_lead.ravel()[src])).astype(edge_flat.dtype), old)
        edge_flat[cell] = progress
        arrived = pushed & (progress >= 1.0)
        # Minutes since arrival; the earliest front wins (largest overshoot per target).
        overshoot = np.full(ti.size, -1.0)
        np.maximum.at(overshoot, tp[arrived], (progress[arrived] - 1.0) / np.maximum(rate[arrived], 1e-9))
        overshoot = overshoot.astype(np.float32)
        # Mark the SOURCE of every target that was pushed and has not ignited yet.
        # (padded array: True = this source still pushes into an unburned cell)
        waiting_src = np.zeros((h + 2 * PAD, w + 2 * PAD), dtype=bool)
        # Knight pushes count too: the source must keep burning until its 67 m front arrives, or the knight path never
        # completes (the in-between cells light first via the shorter grid moves, but their own fronts are slower than
        # the direct knight path). Cost, measured 2026-10-18: the burning band behind the front is ~60 % thicker than
        # with 8 neighbours; those extra cells are past their flaming time (no embers, drawn as embers). Restricting this
        # to knight pushes with unburned in-between cells turned the no-wind 16-gon back into an octagon (area 0.90).
        waiting = pushed & ~arrived
        if self.max_front_wait_min is not None:
            # Target-fuel smoulder rule (Phase 1b): a source stays lit only for a front that will reach its target
            # at most X minutes after the source's own flaming time ends. A slower front (backing into forest,
            # creeping into a village) is abandoned and no longer keeps the source burning, so fire edges stop
            # "smouldering" for hours around slow fuel. The speed is the ROS INTO the target, so the target's fuel
            # (and slope, wind) decides. Counted from the flaming time, not from "now": measured from now, a source
            # whose fronts arrive one after another chained on for 340 min past flaming (test, 2026-10-21).
            remaining_min = (1.0 - progress) / np.maximum(rate, 1e-9)
            src_age = _padded(age).ravel()[src]
            src_flaming = _padded(self.burn_minutes[r0:r1, c0:c1]).ravel()[src]
            waiting &= src_age + remaining_min - src_flaming <= self.max_front_wait_min
        waiting_src.ravel()[src[waiting]] = True
        still_spreading = waiting_src[PAD:-PAD, PAD:-PAD]

        ignites = overshoot >= 0.0
        new_fire = (ti[ignites], tj[ignites])
        new_lead = np.minimum(overshoot[ignites], dt)  # head start of the new cells, at most one sub-step
        return new_fire, new_lead, still_spreading

    def _burn_out(self, r0, r1, c0, c1, dt, burning, still_spreading, new_fire, new_lead) -> None:
        """Burn-out + ignition bookkeeping of a sub-step (module docstring, 4) inside the box."""
        state = self.state[r0:r1, c0:c1]
        edge = self.edge_progress[:, r0:r1, c0:c1]
        lead = self.lead[r0:r1, c0:c1]
        age = self.burn_age[r0:r1, c0:c1]
        h, w = burning.shape
        lead[burning] = 0.0  # a source's head start is used once
        # A source that burns out during this sub-step still pushed for the whole sub-step (<= 1/4 min error).
        age[burning] += dt
        flaming_over = age >= self.burn_minutes[r0:r1, c0:c1]
        capped = age >= self.burn_minutes[r0:r1, c0:c1] + self.edge_burn_cap[r0:r1, c0:c1]
        # WETTING delays a fire (team D1, 2026-10-15): a cell next to a WET cell keeps smouldering, so it spreads
        # again once the water dries. Putting a burning cell OUT ends it for good (D135, apply_water → BURNED), as do
        # firebreaks and the cap.
        # Only a WET neighbour the cell could spread into once it dries counts (ROS toward it > 0), and only the 8
        # adjacent cells count as "next to" the water (a knight cell two away does not keep a cell burning).
        wi, wj = np.nonzero(state == WET)
        wet_src = np.zeros((h + 2 * PAD, w + 2 * PAD), dtype=bool)
        if wi.size:
            # [8, n]: ROS from each adjacent neighbour into the wet cell
            wet_rate = self.ros[:8, r0 + wi, c0 + wj]
            src_i = wi[None, :] - self.dr[:8, None] + PAD
            src_j = wj[None, :] - self.dc[:8, None] + PAD
            keep = wet_rate > 0
            if self.max_front_wait_min is not None:
                # D1 revised (D135, Charbel 2026-11-08): the source smoulders for the wet cell only if it could still
                # reach it — wet time left + travel d/ROS — within its smoulder limit. Otherwise it burns out and the
                # wetted cell is safe. The limit is flaming time + the SOURCE fuel's smoulder allowance (D183: grass
                # smoulders minutes, forest an hour); without the per-cell allowance, the flat max_front_wait_min.
                src_age = _padded(age)[src_i, src_j]
                src_flaming = _padded(self.burn_minutes[r0:r1, c0:c1])[src_i, src_j]
                wet_left = self.wet_left[r0 + wi, c0 + wj][None, :]
                travel = self.dist_m[:8, None] / np.maximum(wet_rate, 1e-9)
                if self._wet_smoulder_min is None:
                    allowance = self.max_front_wait_min
                else:
                    allowance = _padded(self._wet_smoulder_min[r0:r1, c0:c1])[src_i, src_j]
                keep &= src_age + wet_left + travel - src_flaming <= allowance
            wet_src[src_i[keep], src_j[keep]] = True
        next_to_wet = wet_src[PAD:-PAD, PAD:-PAD]
        keeps_burning = still_spreading | next_to_wet
        state[burning & flaming_over & (~keeps_burning | capped)] = BURNED
        state[new_fire] = BURNING
        self.wet_left[r0:r1, c0:c1][new_fire] = 0.0  # a drying WET cell that ignites has no water left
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
        # Long-range spotting (Phase 1b, 2026-10-21): crown-fire cells loft embers much farther than a surface fire
        # (Mediterranean pine crown runs spot hundreds of metres), so they land up to `crown_max_cells` downwind;
        # surface cells keep min..max_cells. Same number of random draws either way.
        far = np.where(self.crown[rows, cols], cfg["crown_max_cells"], cfg["max_cells"])
        dist = self.rng.integers(cfg["min_cells"], far + 1, size=rows.size)
        lateral = self.rng.normal(0.0, cfg["lateral_sigma_cells"], size=rows.size)
        east, north = bearing_to_vector(self.wind_from_deg + 180.0)  # downwind unit vector
        # Downwind displacement plus sideways scatter (perpendicular vector = (north, -east)).
        tr = np.rint(rows - dist * north - lateral * (-east)).astype(int)
        tc = np.rint(cols + dist * east + lateral * north).astype(int)
        inside = (tr >= 0) & (tr < self.h) & (tc >= 0) & (tc < self.w)
        return self.ignite(tr[inside], tc[inside])

    def _update_fade(self) -> None:
        """Spread multiplier into each WET cell for this step (D135): 0 while more than the last `wet.fade_fraction`
        of `wet.duration_min` is left, then rising linearly to 1 as the cell dries. Embers never land on a WET cell
        (`ignite` only lights UNBURNED cells)."""
        self.wet_fade.fill(0.0)
        wet = self.state == WET
        if not wet.any():
            return
        fade_min = float(self.cfg["wet"]["duration_min"]) * float(self.cfg["wet"].get("fade_fraction", 0.0))
        if fade_min <= 0.0:
            return  # no fade: a WET cell receives nothing until it is dry (sim-v2 behaviour)
        left = self.wet_left[wet]
        self.wet_fade[wet] = np.clip(1.0 - left / fade_min, 0.0, 1.0).astype(np.float32)

    def _update_wet(self, dt_min: float) -> None:
        """WET cells dry out after k minutes and can burn again (a cell put OUT is BURNED, never WET, D135)."""
        wet = self.state == WET
        if not wet.any():
            return
        self.wet_left[wet] -= dt_min
        dried = wet & (self.wet_left <= 0)
        self.state[dried] = UNBURNED
        self.wet_left[dried] = 0.0
