"""Scout drone script (PROJECT.md §5.4, W5 Should).

Orders (sector, mode):
  SCAN   — fly a lawnmower pattern over the sector, revealing 7×7 cells around itself
  HOLD   — hover over the sector centre (keeps watching that spot)
  RETURN — fly back to the staging point and land
Automatic: battery swap (10 min) at the staging point when the battery would not last the
trip home plus 2 minutes; flies at night (thermal camera).

What it sees is written into `self.revealed` (a boolean [H, W] mask for this minute); the env
uses it for the seen-mask channel when partial observability is on (v2 POMDP).
"""

from __future__ import annotations

import numpy as np

from src.contract import CELL_SIZE_M, DroneMode, UnitStatus, UnitType, sector_bounds, sector_center_m
from src.units.base import Unit, WorldContext, cell_center, cell_of, on_map


class Drone(Unit):
    unit_type = UnitType.DRONE
    n_modes = 3
    config_key = "drone"
    fights_fire = False  # a scout: SCAN is WORKING, but it puts nothing on the fire

    def __init__(
        self, slot: int, index_of_type: int, cfg: dict, arrive_min: float, staging_xy: tuple[float, float]
    ):
        super().__init__(slot, index_of_type, cfg, arrive_min, *staging_xy)
        self.speed = cfg["speed_mps"] * 60.0  # m/min
        self.battery_min = float(cfg["endurance_min"])
        self.swap_left = 0.0
        self.waypoints: list[tuple[float, float]] = []
        self.revealed: np.ndarray | None = None
        self.flying = False

    def default_mode(self) -> int:
        return int(DroneMode.RETURN)

    def fuel_fraction(self) -> float:
        """Battery left, 0–1."""
        return self.battery_min / self.cfg["endurance_min"]

    def fuel_left_min(self) -> float:
        return self.battery_min

    @property
    def disabled(self) -> bool:
        """`drone.enabled: false` (v1): the slot exists but is masked to RETURN and never drawn."""
        return not self.cfg.get("enabled", True)

    def available(self, t_min: float) -> bool:
        """Disabled drones (v1: `drone.enabled: false`) are never available: their slot stays in the
        contract's obs/action but is masked, shows available = 0 and is not drawn in channel 12."""
        return bool(self.cfg["enabled"]) and super().available(t_min)

    def set_order(self, sector: int, mode: int) -> None:
        super().set_order(sector, mode)
        if self.order_changed:
            self.waypoints = []

    def _lawnmower(self, n_cells: int) -> list[tuple[float, float]]:
        """Serpentine lanes across the sector spaced one footprint apart."""
        r0, r1, c0, c1 = sector_bounds(self.order_sector, n_cells)
        half = self.cfg["footprint_cells"] // 2
        lanes = list(range(r0 + half, r1, self.cfg["footprint_cells"]))
        if lanes[-1] < r1 - 1 - half:
            lanes.append(r1 - 1 - half)
        points = []
        for i, row in enumerate(lanes):
            cols = (c0 + half, c1 - 1 - half) if i % 2 == 0 else (c1 - 1 - half, c0 + half)
            points += [cell_center(row, cols[0]), cell_center(row, cols[1])]
        return points

    def _reveal(self, shape: tuple[int, int]) -> None:
        """Mark the footprint around the current position as seen."""
        if not on_map(self.x, self.y, shape[0]):
            return
        r, c = cell_of(self.x, self.y, shape[0])
        half = self.cfg["footprint_cells"] // 2
        self.revealed[max(r - half, 0) : r + half + 1, max(c - half, 0) : c + half + 1] = True

    def _fly(self, ctx: WorldContext, tx: float, ty: float, budget: float) -> tuple[bool, float]:
        """Fly in short hops so every cell passed under the camera is revealed."""
        hop = 3 * CELL_SIZE_M / self.speed  # minutes per 3-cell hop
        arrived = False
        while budget > 1e-9:
            step = min(hop, budget)
            arrived, left = self.move_towards(tx, ty, self.speed, step)
            budget -= step - left
            self._reveal(ctx.fire.state.shape)
            if arrived:
                break
        return arrived, budget

    def tick(self, ctx: WorldContext, dt_min: float = 1.0) -> None:
        self.revealed = np.zeros(ctx.fire.state.shape, dtype=bool)
        if not self.available(ctx.t_min) or not self.cfg["enabled"]:
            self.status = UnitStatus.IDLE
            return
        budget = dt_min
        home = ctx.staging_xy
        if self.swap_left > 0:
            used = min(budget, self.swap_left)
            self.swap_left -= used
            self.status = UnitStatus.REFILLING
            if self.swap_left > 1e-9:
                return
            self.battery_min = float(self.cfg["endurance_min"])
            budget -= used
        minutes_home = np.hypot(home[0] - self.x, home[1] - self.y) / self.speed
        low_battery = self.flying and self.battery_min < minutes_home + 2.0
        if low_battery or self.order_mode == DroneMode.RETURN:
            arrived, budget = self._fly(ctx, *home, budget)
            self.status = UnitStatus.TRAVELING
            if arrived:
                self.flying = False
                if low_battery or self.battery_min < self.cfg["endurance_min"]:
                    self.swap_left = float(self.cfg["swap_min"])
                    self.status = UnitStatus.REFILLING
                else:
                    self.status = UnitStatus.IDLE
        elif self.order_mode == DroneMode.HOLD:
            self.flying = True
            arrived, budget = self._fly(ctx, *sector_center_m(self.order_sector, ctx.n_cells), budget)
            self.status = UnitStatus.WORKING if arrived else UnitStatus.TRAVELING
        else:  # SCAN
            self.flying = True
            if not self.waypoints:
                self.waypoints = self._lawnmower(ctx.n_cells)
            for _ in range(len(self.waypoints) + 1):
                if budget <= 1e-9:
                    break
                arrived, budget = self._fly(ctx, *self.waypoints[0], budget)
                if arrived:
                    self.waypoints.append(self.waypoints.pop(0))  # loop the pattern
            self.status = UnitStatus.WORKING
        if self.flying or self.status == UnitStatus.TRAVELING:
            self.battery_min = max(self.battery_min - dt_min, 0.0)
            self.busy_min += dt_min
