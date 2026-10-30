# WIP, NOT USED YET (2026-10-30): Phase 4d draft. Nothing imports this module and no test runs it;
# it needs RoadGraph.route / step_minutes / nearest_edge_cell and the 4d context fields, which do not exist yet.
"""Fire engine script: a truck with a tank and a hose crew that drives on roads only (SIM-V2 Phase 4d, D100).

Orders (sector, mode), as the v1 crew (src/units/crew.py) but tied to the road network:
  ATTACK  — spray the nearest burning cell of the sector from a PARK CELL: a road cell the engine can reach that
            is within hose reach (`hose_reach_cells`) of the target and outside the safety zone
  LINE    — hose lay: wet the cells along the sector edge that faces the fire, one cell per minute, each from a
            park cell within hose reach (edge cells no road gets close enough to are skipped)
  REFILL  — drive to the nearest roadside water point and fill (hook-up + tank / pump rate)
  RETREAT — drive back to the staging point (a road cell) and wait
Automatic: the safety rule of the v1 crews, but the escape is a drive along the road to the nearest reachable road
cell at least `retreat_clearance_cells` from the fire; with no such cell the engine stays put.
Without a road layer (synthetic maps, a tile without a road cache) the engine drives like the v1 crew (terrain
router, src/units/pathing.py).
"""

from __future__ import annotations

import numpy as np
from scipy import ndimage

from src.contract import CELL_SIZE_M, UnitStatus, UnitType
from src.units.base import WorldContext, cell_center, cell_of, nearest_point, on_map
from src.units.crew import BURNING, UNBURNED, Crew
from src.units.roaddrive import RoadTrip


class Engine(Crew):
    unit_type = UnitType.ENGINE

    def __init__(
        self,
        slot: int,
        index_of_type: int,
        cfg: dict,
        arrive_min: float,
        start_xy: tuple[float, float],
        offmap_speed_kmh: float,
    ):
        super().__init__(slot, index_of_type, cfg, arrive_min, start_xy)
        self.trip = RoadTrip(offmap_speed_kmh * 1000.0 / 60.0)
        self.park: tuple[int, int] | None = None  # current park cell for the ATTACK target / the line cell
        self._search: tuple | None = None  # (t_min, start cell, minutes to every cell) of this minute

    def set_order(self, sector: int, mode: int) -> None:
        super().set_order(sector, mode)
        if self.order_changed:
            self.park = None

    # ------------------------------------------------------------ road helpers
    def _drive_minutes(self, ctx: WorldContext) -> np.ndarray:
        """Drive minutes from the engine (or from its entry cell if it is off the map) to every cell, this minute."""
        roads = ctx.roads
        if on_map(self.x, self.y, ctx.n_cells):
            start = cell_of(self.x, self.y, ctx.n_cells)
        else:
            start = roads.nearest_edge_cell(self.x, self.y)
        if self._search is None or self._search[:2] != (ctx.t_min, start):
            minutes = (
                roads.minutes_from([start], ctx.fire.state == BURNING)
                if start
                else np.full(roads.speed.shape, np.inf)
            )
            self._search = (ctx.t_min, start, minutes)
        return self._search[2]

    def _fire_gap(self, ctx: WorldContext) -> np.ndarray:
        """Chebyshev distance (cells) of every cell to the nearest burning cell (large where nothing burns)."""
        burning = ctx.fire.state == BURNING
        if not burning.any():
            return np.full(burning.shape, 10**6, dtype=np.int32)
        return ndimage.distance_transform_cdt(~burning, metric="chessboard")

    def _park_cell(self, ctx: WorldContext, target: tuple[int, int]) -> tuple[int, int] | None:
        """The reachable road cell within hose reach of `target` and outside the safety zone, quickest to drive to.
        Keeps the current park cell while it still qualifies (no new search)."""
        reach, safety = self.cfg["hose_reach_cells"], self.cfg["safety_radius_cells"]
        gap = None
        if (
            self.park is not None
            and max(abs(self.park[0] - target[0]), abs(self.park[1] - target[1])) <= reach
        ):
            gap = self._fire_gap(ctx)
            if gap[self.park] > safety:
                return self.park
        gap = self._fire_gap(ctx) if gap is None else gap
        minutes = self._drive_minutes(ctx)
        r0, c0 = max(target[0] - reach, 0), max(target[1] - reach, 0)
        box = minutes[r0 : target[0] + reach + 1, c0 : target[1] + reach + 1]
        ok = np.isfinite(box) & (gap[r0 : target[0] + reach + 1, c0 : target[1] + reach + 1] > safety)
        if not ok.any():
            return None
        i = int(np.argmin(np.where(ok, box, np.inf)))
        self.park = (r0 + i // box.shape[1], c0 + i % box.shape[1])
        return self.park

    # ------------------------------------------------------------ movement
    def _go(
        self, ctx: WorldContext, tx: float, ty: float, budget: float, escaping: bool = False
    ) -> tuple[bool, float]:
        """Drive on the road network; never into the safety zone unless escaping. Arrived = at the target point
        (or its own road cell); a target no road reaches is never 'arrived' (the engine waits nearest to it)."""
        if ctx.roads is None:
            return super()._go(ctx, tx, ty, budget, escaping)
        old = (self.x, self.y)
        arrived, left = self.trip.drive(self, ctx.roads, ctx.fire.state == BURNING, tx, ty, budget)
        if not escaping and self._fire_distance_cells(ctx) <= self.cfg["safety_radius_cells"]:
            self.x, self.y = old
            self.trip.reset()  # the stored route no longer starts here
            return False, 0.0
        return arrived and self.trip.reaches, left

    def _escape_point(self, ctx: WorldContext) -> tuple[float, float]:
        """The reachable road cell ≥ retreat_clearance cells from the fire with the shortest drive (else stay)."""
        if ctx.roads is None:
            return super()._escape_point(ctx)
        minutes = np.where(
            self._fire_gap(ctx) >= self.cfg["retreat_clearance_cells"], self._drive_minutes(ctx), np.inf
        )
        if not np.isfinite(minutes).any():
            return self.x, self.y
        r, c = np.unravel_index(int(np.argmin(minutes)), minutes.shape)
        return cell_center(int(r), int(c))

    # ------------------------------------------------------------ ATTACK, LINE, REFILL
    def _standoff_cell(self, ctx: WorldContext, target: tuple[int, int]) -> tuple[int, int] | None:
        """ATTACK: where to park (a road cell within hose reach); with roads off, the v1 standoff ring."""
        if ctx.roads is None:
            return super()._standoff_cell(ctx, target)
        return self._park_cell(ctx, target)

    def _work_line(self, ctx: WorldContext, budget: float) -> float:
        """Hose lay: wet the next edge cell from a park cell within hose reach (1 cell / min, water per cell)."""
        if ctx.roads is None:
            return super()._work_line(ctx, budget)
        litres = self.cfg["water_per_cell_L"]
        if self.water_L < litres:
            self.refilling = True  # the tank is empty: refill, then carry on with the line
            return budget
        if not self.line_cells:
            self._plan_line(ctx)
        while self.line_cells and ctx.fire.state[self.line_cells[0]] != UNBURNED:
            self.line_cells.pop(0)  # burning / burned / already wet / non-fuel: skip
        if not self.line_cells:
            self.status = UnitStatus.IDLE
            return 0.0
        cell = self.line_cells[0]
        r, c = cell_of(self.x, self.y, ctx.n_cells)
        reach = self.cfg["hose_reach_cells"]
        if on_map(self.x, self.y, ctx.n_cells) and max(abs(cell[0] - r), abs(cell[1] - c)) <= reach:
            ctx.fire.apply_water(*cell, litres=litres * self.cfg["delivery_efficiency"])
            x, y = cell_center(*cell)
            ctx.events.append({"type": "spray", "x": x, "y": y, "liters": litres, "unit": self.uid})
            self.water_L -= litres
            ctx.water_used_L += litres
            self.line_cells.pop(0)
            self.status = UnitStatus.WORKING
            return 0.0
        park = self._park_cell(ctx, cell)
        if park is None:
            self.line_cells.pop(0)  # no road gets within hose reach of this cell
            return budget
        arrived, left = self._go(ctx, *cell_center(*park), budget)
        self.status = UnitStatus.TRAVELING
        return left if arrived else 0.0

    def _water_point(self, ctx: WorldContext) -> tuple[float, float]:
        """Roadside water points only (an engine fills from a hydrant / tank it can park at)."""
        points = ctx.engine_water_points_xy if ctx.roads is not None else ctx.water_points_xy
        return nearest_point(points, self.x, self.y)

    def _fill_minutes(self) -> float:
        """Hook-up + tank / pump rate (D100: 3 min + 3,000 L at 500 L/min = 9 min) 🔴."""
        return float(self.cfg["fill_hookup_min"] + self.capacity_L / self.cfg["fill_rate_L_per_min"])


__all__ = ["Engine", "CELL_SIZE_M"]
