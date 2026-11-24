"""Hand crew script: ~20 people with hand tools and no water, brought by their own transport (D100, D140).

With a road layer a hand crew works like an engine crew on the LINE order: the transport drives on the road network and
parks within walking distance, the crew gets off, walks over passable cells, cuts the line and rides on when the next
cell is too far from the transport. That code is the engine's (src/units/engine.py); this class adds the hand crew's
own orders and has no tank and no hose.

Orders (sector, mode):
  LINE    — cut a fireline along the edge of the sector that faces the fire, one cell at a time, at the
            hand-line production rate of the cell's fuel (the same LINE rule as the engine crews)
  RETREAT — the crew gets back in the transport, which drives to the staging point and waits
  HOLD    — stay where it is
Automatic, whatever the order: the engine crews' safety rules. It cuts no cell next to flames of
`direct_attack_max_flame_m` or more (1.2 m, the limit for hand tools).
Without a road layer (synthetic maps) the crew walks straight, slowed by slope, as before.
"""

from __future__ import annotations

from src.contract import HandCrewMode, UnitStatus, UnitType
from src.units.base import WorldContext, tobler_factor
from src.units.engine import Engine


class HandCrew(Engine):
    unit_type = UnitType.HANDCREW
    n_modes = len(HandCrewMode)
    config_key = "handcrew"

    def default_mode(self) -> int:
        return int(HandCrewMode.RETREAT)

    def _mode_name(self) -> str:
        return HandCrewMode(self.order_mode).name.lower()

    def _on_hose(self) -> bool:
        return False  # no water, no hose

    def _keeps_crew_out(self) -> bool:
        return self.order_mode in (HandCrewMode.LINE, HandCrewMode.HOLD)

    def _works(self) -> bool:
        """Only LINE is work at the fire (D214 stuck rule); HOLD and RETREAT are stand-by orders."""
        return self.order_mode == HandCrewMode.LINE

    def _go(
        self, ctx: WorldContext, tx: float, ty: float, budget: float, escaping: bool = False
    ) -> tuple[bool, float]:
        """With roads: the transport drives like an engine. Without: walk straight, slowed by slope; never step into
        the safety zone unless escaping."""
        if ctx.roads is not None:
            return super()._go(ctx, tx, ty, budget, escaping)
        old, n_points = (self.x, self.y), len(self.trail)
        speed = self.walk * tobler_factor(ctx, self.x, self.y, self.heading_to(tx, ty))
        arrived, left = self.move_towards(tx, ty, speed, budget)
        if not escaping and self._fire_distance_cells(ctx) <= self.cfg["safety_radius_cells"]:
            self.back_to(old, n_points)
            return False, 0.0
        return arrived, left

    def _run_order(self, ctx: WorldContext, budget: float, dt_min: float) -> None:
        """Carry out the hand crew's own orders for the rest of the minute."""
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
