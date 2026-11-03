"""Hand crew script: ~20 people on foot with hand tools, no water (SIM-V2 Phase 4c/4d, D100).

Orders (sector, mode):
  LINE    — cut a fireline along the edge of the sector that faces the fire, one cell at a time, at the
            hand-line production rate of the cell's fuel (the same LINE rule as the v1 crews)
  RETREAT — go back to the staging point and wait
  HOLD    — stay where it is
Automatic, whatever the order: the engine crews' safety rule (fire within 2 cells → move away until it is
≥ 5 cells away, along the safest clear direction).
Movement: walking speed × Tobler's slope factor (4c); 4d adds the road transport and the on-foot router.
"""

from __future__ import annotations

from src.contract import HandCrewMode, UnitStatus, UnitType
from src.units.base import Unit, WorldContext, tobler_factor
from src.units.crew import Crew


class HandCrew(Crew):
    unit_type = UnitType.HANDCREW
    n_modes = len(HandCrewMode)

    def __init__(
        self, slot: int, index_of_type: int, cfg: dict, arrive_min: float, start_xy: tuple[float, float]
    ):
        Unit.__init__(self, slot, index_of_type, cfg, arrive_min, *start_xy)
        self.capacity_L = self.water_L = 0.0  # hand tools only
        self.walk = cfg["walk_speed_kmh"] * 1000.0 / 60.0  # m/min
        self.drive = cfg["drive_speed_kmh"] * 1000.0 / 60.0
        self.line_cells: list[tuple[int, int]] = []
        self.cut_progress_m = 0.0
        self.filling_left = 0.0
        self.refilling = False
        self.retreating = False
        self.caught = False
        self.waypoints: list[tuple[float, float]] = []
        self.route_goal: tuple[int, int] | None = None
        self.route_reaches = True

    def default_mode(self) -> int:
        return int(HandCrewMode.RETREAT)

    def _go(
        self, ctx: WorldContext, tx: float, ty: float, budget: float, escaping: bool = False
    ) -> tuple[bool, float]:
        """Walk straight towards (tx, ty), slowed by slope; never step into the safety zone unless escaping."""
        old, n_points = (self.x, self.y), len(self.trail)
        speed = self.walk * tobler_factor(ctx, self.x, self.y, self.heading_to(tx, ty))
        arrived, left = self.move_towards(tx, ty, speed, budget)
        if not escaping and self._fire_distance_cells(ctx) <= self.cfg["safety_radius_cells"]:
            self.back_to(old, n_points)
            return False, 0.0
        return arrived, left

    def tick(self, ctx: WorldContext, dt_min: float = 1.0) -> None:
        if not self.available(ctx.t_min):
            self.status = UnitStatus.CAUGHT if self.injured else UnitStatus.IDLE
            return
        if self._safety_retreat(ctx):
            self.busy_min += dt_min
            return
        budget = dt_min
        if self.order_mode == HandCrewMode.LINE:
            for _ in range(4):
                if budget <= 1e-9:
                    break
                budget = self._work_line(ctx, budget)
        elif self.order_mode == HandCrewMode.RETREAT:
            arrived, _ = self._go(ctx, *ctx.staging_xy, budget)
            self.status = UnitStatus.IDLE if arrived else UnitStatus.TRAVELING
        else:  # HOLD
            self.status = UnitStatus.IDLE
        if self.status != UnitStatus.IDLE:
            self.busy_min += dt_min
