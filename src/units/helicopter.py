"""Water-bombing helicopter script (PROJECT.md §5.4).

Orders (sector, mode):
  DROP   — fly to the sector, pick a target, drop 700 L, auto-refill at the dip site, come back, repeat.
           Interception (Phase 4e, D106): the target is the unburned cell of the sector that the fire reaches soonest
           but not before the helicopter can drop on it (arrival map ≥ ETA), re-picked every minute on the way.
  REFILL — fill the bucket, then wait landed at the sector (pre-positioning, no flight cost)
  HOLD   — stand down: fly back to base and stay landed (no flight cost)
Automatic, whatever the order:
  - refuel at base when fuel left < time to base + reserve (≈ 2 h endurance, 20 min refuel)
  - grounded at night (18:00–06:00): fly home and stay there; refuels meanwhile

Internally the script is a small state machine (`self.phase`). Each tick has a 1-minute budget;
every phase spends part of it (flying, filling, dropping, refuelling), so cycle times are exact:
one refill cycle = 2 × distance / speed + fill time + drop time (tested in tests/test_units.py).
"""

from __future__ import annotations

import numpy as np

from src.contract import CELL_SIZE_M, HeliMode, UnitStatus, UnitType, sector_bounds, sector_center_m
from src.fire.moisture import in_hours
from src.fire.terrain import bearing_to_vector
from src.units.base import Unit, WorldContext, cell_center, cell_of, nearest_point

BURNING, UNBURNED = 1, 0


class Helicopter(Unit):
    unit_type = UnitType.HELI
    n_modes = 3
    config_key = "helicopter"
    home = "heli_base"

    def __init__(
        self, slot: int, index_of_type: int, cfg: dict, arrive_min: float, base_xy: tuple[float, float]
    ):
        super().__init__(slot, index_of_type, cfg, arrive_min, *base_xy)
        self.capacity_L = cfg["bucket_L"]
        self.water_L = cfg["bucket_L"]  # leaves base with a full bucket from a nearby source
        # D219: cruise speed (m/min) with the bucket slung (to the fire / dip) and without it (back to the helibase);
        # `speed` is the speed of the current leg (set by _advance), slung at the start.
        self._speed_bucket = cfg["speed_bucket_kmh"] * 1000.0 / 60.0
        self._speed_clean = cfg["speed_clean_kmh"] * 1000.0 / 60.0
        self.speed = self._speed_bucket
        self.fuel_min = float(cfg["endurance_min"])
        self.phase = "landed"  # landed | flying | filling | dropping | refueling
        self.phase_left = 0.0  # minutes left in a timed phase (fill, drop, refuel)
        self.goal = "base"  # where the current flight goes: base | dip | sector
        self.target_cell: tuple[int, int] | None = None
        self.intercepting = False  # the current target came from interception (reason "intercept")
        self.airborne_min = 0.0  # total flight minutes (reward cost, info["flight_min"])

    def default_mode(self) -> int:
        return int(HeliMode.HOLD)

    def report(self, t_min: float) -> dict:
        """Base report + the straight-line ETA to the aim at cruise speed (helicopters fly straight)."""
        out = super().report(t_min)
        if out["target"] is not None:
            out["eta_min"] = round(
                float(np.hypot(self.aim[0] - self.x, self.aim[1] - self.y)) / self.speed, 1
            )
        return out

    def fuel_fraction(self) -> float:
        return self.fuel_min / self.cfg["endurance_min"]

    def fuel_left_min(self) -> float:
        return self.fuel_min

    def stand_down_only(self, night: bool) -> bool:
        """Grounded after dark: no DROP / REFILL, only HOLD."""
        return night

    # ------------------------------------------------------------ helpers
    def is_night(self, ctx: WorldContext) -> bool:
        return in_hours(ctx.hour, self.cfg["night_hours"])

    def _base(self, ctx: WorldContext) -> tuple[float, float]:
        return ctx.heli_base_xy

    def _dip(self, ctx: WorldContext) -> tuple[float, float]:
        return nearest_point(ctx.dip_sites_xy, self.x, self.y)

    def _minutes_to(self, xy: tuple[float, float]) -> float:
        """Minutes to `xy` at the speed of a leg back to the helibase (the only use: the fuel rule, D219)."""
        return float(np.hypot(xy[0] - self.x, xy[1] - self.y)) / self._speed_clean

    def _needs_fuel(self, ctx: WorldContext) -> bool:
        return self.fuel_min < self._minutes_to(self._base(ctx)) + self.cfg["fuel_reserve_min"]

    def _eta_min(self, ctx: WorldContext, x: np.ndarray, y: np.ndarray) -> np.ndarray:
        """Minutes until this helicopter can drop on points (x, y): fly there (via the dip site if the bucket is
        empty, + fill time) + the drop time."""
        if self.water_L > 0:
            fly = np.hypot(x - self.x, y - self.y) / self._speed_bucket
        else:
            dx, dy = self._dip(ctx)
            fly = (np.hypot(dx - self.x, dy - self.y) + np.hypot(x - dx, y - dy)) / self._speed_bucket + self.cfg[
                "fill_min"
            ]
        return fly + self.cfg["drop_min"]

    def intercept_target(self, ctx: WorldContext) -> tuple[int, int] | None:
        """Interception (Phase 4e): among the sector's unburned cells the fire reaches no sooner than the helicopter's
        ETA, the one it reaches soonest (= just ahead of the front on arrival); within `intercept_tie_min` of that,
        the most valuable, then the nearest. None when the arrival map shows no such cell."""
        if ctx.arrival_min is None:
            return None
        r0, r1, c0, c1 = sector_bounds(self.order_sector, ctx.n_cells)
        arrival = ctx.arrival_min[r0:r1, c0:c1]
        rows, cols = np.nonzero((ctx.fire.state[r0:r1, c0:c1] == UNBURNED) & np.isfinite(arrival))
        if rows.size == 0:
            return None
        arr = arrival[rows, cols]
        rows, cols = rows + r0, cols + c0
        x, y = (cols + 0.5) * CELL_SIZE_M, (rows + 0.5) * CELL_SIZE_M
        ok = arr >= self._eta_min(ctx, x, y)
        if not ok.any():
            return None
        rows, cols, arr, x, y = rows[ok], cols[ok], arr[ok], x[ok], y[ok]
        near = arr <= arr.min() + self.cfg["intercept_tie_min"]
        rows, cols, x, y = rows[near], cols[near], x[near], y[near]
        i = int(np.lexsort((np.hypot(x - self.x, y - self.y), -ctx.value[rows, cols]))[0])
        return int(rows[i]), int(cols[i])

    def choose_target(self, ctx: WorldContext) -> tuple[int, int] | None:
        """Target cell in the ordered sector: the interception cell (Phase 4e), else the v1 rule (§5.4 script).

        1. Most-threatened asset = the unburned cell with the highest value × threat.
        2. Candidate = the burning cell of the sector closest to that asset.
        3. Aim one cell *ahead of the front*: the unburned neighbour of the candidate on the side
           of the asset (pre-wets fuel the fire is about to reach); otherwise the burning cell itself.
        """
        target = self.intercept_target(ctx)
        self.intercepting = target is not None
        if target is not None:
            return target
        r0, r1, c0, c1 = sector_bounds(self.order_sector, ctx.n_cells)
        rows, cols = np.nonzero(ctx.fire.state[r0:r1, c0:c1] == BURNING)
        if rows.size == 0:
            return None
        rows, cols = rows + r0, cols + c0
        priority = np.where(ctx.fire.state == UNBURNED, ctx.value * ctx.threat, 0.0)
        if priority.max() > 0:
            ar, ac = np.unravel_index(int(np.argmax(priority)), priority.shape)
        else:
            ar, ac = (r0 + r1) // 2, (c0 + c1) // 2
        i = int(np.argmin((rows - ar) ** 2 + (cols - ac) ** 2))
        br, bc = int(rows[i]), int(cols[i])
        step_r, step_c = int(np.sign(ar - br)), int(np.sign(ac - bc))
        ahead = (br + step_r, bc + step_c)
        h, w = ctx.fire.state.shape
        if (
            (step_r or step_c)
            and 0 <= ahead[0] < h
            and 0 <= ahead[1] < w
            and ctx.fire.state[ahead] == UNBURNED
        ):
            return ahead
        # No fuel to wet ahead: a drop straight on the flames, only where the flames are short enough (D139, hauling
        # chart). The burning cell nearest the asset among those; none = wait for a target.
        cool = ctx.flame_length_m()[rows, cols] < self.cfg["direct_attack_max_flame_m"]
        if not cool.any():
            return None
        rows, cols = rows[cool], cols[cool]
        i = int(np.argmin((rows - ar) ** 2 + (cols - ac) ** 2))
        return int(rows[i]), int(cols[i])

    def _drop(self, ctx: WorldContext) -> None:
        """Release the bucket over the target, compensating for wind drift.

        Water drifts downwind by drift_m_per_mps × wind speed; the script aims upwind by the
        same amount, so only the random aiming error remains.
        """
        tr, tc = self.target_cell
        tx, ty = cell_center(tr, tc)
        east, north = bearing_to_vector(ctx.wind_from_deg + 180.0)
        drift = self.cfg["drift_m_per_mps"] * ctx.wind_speed_mps
        aim_x, aim_y = tx - east * drift, ty + north * drift  # aim upwind (y grows south)
        sigma = self.cfg["aim_error_sigma_m"]
        land_x = aim_x + east * drift + ctx.rng.normal(0.0, sigma)
        land_y = aim_y - north * drift + ctx.rng.normal(0.0, sigma)
        n_cells = max(1, int(round(self.water_L / self.cfg["coverage_L_per_m2"] / CELL_SIZE_M**2)))
        # D4: only part of the drop reaches the fuel (drift, canopy interception) — effective litres.
        effective_per_cell = self.water_L * self.cfg["delivery_efficiency"] / n_cells
        lr, lc = cell_of(land_x, land_y, ctx.n_cells)
        for dr, dc in [(0, 0), (0, 1), (1, 0), (0, -1), (-1, 0)][:n_cells]:
            r, c = lr + dr, lc + dc
            if 0 <= r < ctx.fire.h and 0 <= c < ctx.fire.w:
                ctx.fire.apply_water(r, c, litres=effective_per_cell, by=self.uid)
        ctx.events.append(
            {
                "type": "drop",
                "x": round(land_x, 1),
                "y": round(land_y, 1),
                "liters": self.water_L,
                "unit": self.uid,
            }
        )
        ctx.water_used_L += self.water_L
        self.water_L = 0.0

    # ------------------------------------------------------------ main script
    def tick(self, ctx: WorldContext, dt_min: float = 1.0) -> None:
        if not self.available(ctx.t_min):
            self.status, self.aim = UnitStatus.IDLE, None
            return
        budget = dt_min
        for _ in range(8):  # a few phase changes can happen inside one minute
            if budget <= 1e-9:
                break
            budget = self._advance(ctx, budget)
        if self.phase in ("flying", "dropping", "filling"):
            self.airborne_min += dt_min
            self.fuel_min = max(self.fuel_min - dt_min, 0.0)
            self.busy_min += dt_min

    def _goal_for_order(self, ctx: WorldContext) -> str:
        """Where the helicopter should be heading right now."""
        night = self.is_night(ctx)
        if night or self._needs_fuel(ctx) or self.order_mode == HeliMode.HOLD:
            return "base"
        if self.water_L < self.capacity_L and (self.order_mode == HeliMode.REFILL or self.water_L <= 0):
            return "dip"
        return "sector"

    def _advance(self, ctx: WorldContext, budget: float) -> float:
        """Spend part of the minute in the current phase; return the minutes left."""
        # Timed phases run to completion first.
        if self.phase in ("filling", "dropping", "refueling") and self.phase_left > 0:
            used = min(budget, self.phase_left)
            self.phase_left -= used
            budget -= used
            self.reason = {"filling": "fill_bucket", "dropping": "drop", "refueling": "refuel"}[self.phase]
            if self.phase_left > 1e-9:
                self.status = {"filling": UnitStatus.REFILLING, "dropping": UnitStatus.WORKING,
                               "refueling": UnitStatus.REFUELING}[self.phase]  # fmt: skip
                return 0.0
            if self.phase == "filling":
                self.water_L = self.capacity_L
            elif self.phase == "dropping":
                self._drop(ctx)
            elif self.phase == "refueling":
                self.fuel_min = float(self.cfg["endurance_min"])
            self.phase = "flying" if self.phase != "refueling" else "landed"
            return budget

        goal = self._goal_for_order(ctx)
        night = self.is_night(ctx)
        self.speed = self._speed_clean if goal == "base" else self._speed_bucket  # D219

        if goal == "base":
            self.aim = self._base(ctx)
            self.reason = "night" if night else "low_fuel" if self._needs_fuel(ctx) else "hold"
            arrived, budget = self.move_towards(*self.aim, self.speed, budget)
            if not arrived:
                self.phase, self.status = "flying", UnitStatus.TRAVELING
                return 0.0
            # Refuel at base when low (or overnight); a half-full helicopter can launch again at once.
            if self.fuel_min < self.cfg["endurance_min"] * (1.0 if night else 0.5):
                self.phase, self.phase_left = "refueling", float(self.cfg["refuel_min"])
                self.status = UnitStatus.REFUELING
                return budget
            self.phase = "landed"
            self.status = UnitStatus.GROUNDED if night else UnitStatus.IDLE
            return 0.0

        if goal == "dip":
            self.aim = self._dip(ctx)
            self.reason = "refill" if self.order_mode == HeliMode.REFILL else "bucket_empty"
            arrived, budget = self.move_towards(*self.aim, self.speed, budget)
            if not arrived:
                self.phase, self.status = "flying", UnitStatus.TRAVELING
                return 0.0
            self.phase, self.phase_left = "filling", float(self.cfg["fill_min"])
            self.status = UnitStatus.REFILLING
            return budget

        # goal == "sector"
        sx, sy = sector_center_m(self.order_sector, ctx.n_cells)
        self.reason = "to_sector"
        if self.order_mode == HeliMode.DROP:
            self.target_cell = self.choose_target(ctx)  # re-target every minute on the way (interception, 4e)
            if self.target_cell is not None:
                sx, sy = cell_center(*self.target_cell)
                self.reason = "intercept" if self.intercepting else "attack_front"
            else:
                self.reason = "no_target"
        self.aim = (sx, sy)
        arrived, budget = self.move_towards(sx, sy, self.speed, budget)
        if not arrived:
            self.phase, self.status = "flying", UnitStatus.TRAVELING
            return 0.0
        if self.order_mode == HeliMode.DROP:
            target = self.choose_target(ctx)  # re-check on arrival (§5.4 "on arrival")
            if target is not None and target != self.target_cell:
                # D182: the target changed on arrival: fly to the new cell first, then drop on it (no second re-check,
                # so two cells can never send the helicopter back and forth). Before, it dropped from where it stood.
                self.target_cell = target
                arrived, budget = self.move_towards(*cell_center(*target), self.speed, budget)
                if not arrived:
                    self.phase, self.status = "flying", UnitStatus.TRAVELING
                    return 0.0
            self.target_cell = target
            if self.target_cell is not None:
                self.phase, self.phase_left = "dropping", float(self.cfg["drop_min"])
                self.status = UnitStatus.WORKING
                return budget
        # Nothing to drop on (WAITING for a target) or REFILL done (IDLE): land at the sector, no fuel burnt.
        self.reason = "no_target" if self.order_mode == HeliMode.DROP else "standby"
        self.phase = "landed"
        self.status = UnitStatus.WAITING if self.order_mode == HeliMode.DROP else UnitStatus.IDLE
        return 0.0
