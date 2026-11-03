"""Fire engine script: a truck with a tank that drives on roads only, and its crew who walk out to cut line
(SIM-V2 Phase 4d, D100, D103).

Orders (sector, mode), as the v1 crew (src/units/crew.py) but tied to the road network:
  ATTACK  — spray the target cell from a PARK CELL: a road cell the truck can reach that is within hose reach
            (`hose_reach_cells`) of the target and outside the safety zone. The crew stays with the truck.
  LINE    — the crew gets off at a park cell and WALKS (passable cells only, Tobler × land-cover walk factor) to
            the line along the sector edge that faces the fire, cuts it at the hand-line rate, and walks back to
            the truck when the next cell is beyond `max_walk_m` of it (the truck then moves to a closer park cell).
  REFILL  — drive to the nearest roadside water point and fill (hook-up + tank / pump rate, D100)
  RETREAT — the crew walks back, the truck drives to the staging point (a road cell) and waits
Any order other than LINE first brings the crew back to the truck.
Automatic: the safety rule of the v1 crews. A crew on foot walks away from the fire (to the truck if the truck is
safe, else the safest clear direction) over passable cells; a truck with its crew aboard drives along the road to
the nearest road cell at least `retreat_clearance_cells` from the fire.
No stacking: an engine does not park within `park_gap_cells` of another engine's park cell, and two engines do not
pick targets within `target_gap_cells` of each other (`ctx.claims`).
Without a road layer (synthetic maps, a tile without a road cache) the engine drives like the v1 crew (terrain
router, src/units/pathing.py).
"""

from __future__ import annotations

import numpy as np

from src.contract import CELL_SIZE_M, CrewMode, UnitStatus, UnitType
from src.units.base import WorldContext, cell_center, cell_of, nearest_point, on_map
from src.units.crew import BURNING, UNBURNED, WET, Crew
from src.units.roaddrive import RoadTrip


def step_towards(
    x: float, y: float, tx: float, ty: float, speed_m_min: float, budget: float
) -> tuple[float, float, bool, float]:
    """Straight move of a point (the crew on foot). Returns (x, y, arrived, minutes left)."""
    dist = float(np.hypot(tx - x, ty - y))
    if dist <= 1e-6:
        return tx, ty, True, budget
    reach = speed_m_min * budget
    if reach >= dist:
        return tx, ty, True, budget - dist / speed_m_min
    return x + (tx - x) / dist * reach, y + (ty - y) / dist * reach, False, 0.0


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
        self.park: tuple[int, int] | None = None  # current park cell (ATTACK target / LINE cell)
        self.target: tuple[int, int] | None = None  # current ATTACK target cell
        self.crew_on_foot = False
        self.crew_x, self.crew_y = self.x, self.y  # the crew's position (= the truck's while aboard)
        self.walk_wps: list[tuple[float, float]] = []  # remaining walk route (cell centres)
        self.walk_goal: tuple[int, int] | None = None
        self.walk_reaches = True

    def set_order(self, sector: int, mode: int) -> None:
        super().set_order(sector, mode)
        if self.order_changed:
            self.park = self.target = None

    # ------------------------------------------------------------ positions
    def crew_xy(self) -> tuple[float, float]:
        """Where the people are: on foot somewhere, or in the truck."""
        return (self.crew_x, self.crew_y) if self.crew_on_foot else (self.x, self.y)

    def _truck_cell(self, ctx: WorldContext) -> tuple[int, int] | None:
        """The truck's road cell (on the map), or None while it is off the map."""
        return cell_of(self.x, self.y, ctx.n_cells) if on_map(self.x, self.y, ctx.n_cells) else None

    def _component(self, ctx: WorldContext) -> int:
        """The piece of the road network the truck is on (or enters by, from off the map)."""
        roads = ctx.roads
        cell = self._truck_cell(ctx)
        if cell is None or roads.component[cell] < 0:
            cell = roads.nearest_edge_cell(self.x, self.y) if cell is None else roads.nearest_road_cell(*cell)
        return int(roads.component[cell]) if cell is not None else -1

    def _claim(self, ctx: WorldContext, key: str, cell: tuple[int, int] | None) -> None:
        ctx.claims.setdefault(self.uid, {})[key] = cell

    def _others(self, ctx: WorldContext, key: str) -> list[tuple[int, int]]:
        """Cells of kind `key` (park / target) claimed by the other engines."""
        return [c[key] for uid, c in ctx.claims.items() if uid != self.uid and c.get(key) is not None]

    # ------------------------------------------------------------ road driving
    def _park_near(self, ctx: WorldContext, target: tuple[int, int], reach: int) -> tuple[int, int] | None:
        """A reachable road cell within `reach` cells (Chebyshev) of `target`, outside the safety zone, not burning
        and not next to another engine's park cell; the one nearest to `target` (then to the truck) wins.
        Keeps the current park cell while it still qualifies."""
        roads, safety, gap = ctx.roads, self.cfg["safety_radius_cells"], self.cfg["park_gap_cells"]
        fire_gap = ctx.fire_gap()
        others = self._others(ctx, "park")

        def free(cell: tuple[int, int]) -> bool:
            return all(max(abs(cell[0] - o[0]), abs(cell[1] - o[1])) >= gap for o in others)

        if (
            self.park is not None
            and max(abs(self.park[0] - target[0]), abs(self.park[1] - target[1])) <= reach
            and fire_gap[self.park] > safety
            and free(self.park)
        ):
            return self.park
        r0, c0 = max(target[0] - reach, 0), max(target[1] - reach, 0)
        r1, c1 = target[0] + reach + 1, target[1] + reach + 1
        ok = (roads.component[r0:r1, c0:c1] == self._component(ctx)) & (fire_gap[r0:r1, c0:c1] > safety)
        rows, cols = np.nonzero(ok)
        if rows.size == 0:
            return None
        rows, cols = rows + r0, cols + c0
        tr, tc = self._truck_cell(ctx) or target
        order = np.lexsort((np.hypot(rows - tr, cols - tc), np.hypot(rows - target[0], cols - target[1])))
        for i in order:
            cell = (int(rows[i]), int(cols[i]))
            if free(cell):
                return cell
        return None

    def _go(
        self, ctx: WorldContext, tx: float, ty: float, budget: float, escaping: bool = False
    ) -> tuple[bool, float]:
        """Drive on the road network; never into the safety zone unless escaping. Arrived = at the target point
        (or its own road cell); a target no road reaches is never 'arrived' (the truck waits nearest to it)."""
        if ctx.roads is None:
            return super()._go(ctx, tx, ty, budget, escaping)
        old = (self.x, self.y)
        # Plan around the fire's safety zone (not only the burning cells): a truck does not drive past flames that
        # can reach the road within a minute. Escaping, only burning cells are closed (it may start inside the zone).
        blocked = ctx.fire.state == BURNING if escaping else ctx.fire_gap() <= self.cfg["safety_radius_cells"]
        arrived, left = self.trip.drive(self, ctx.roads, blocked, tx, ty, budget)
        if not escaping and self._fire_distance_cells(ctx) <= self.cfg["safety_radius_cells"]:
            self.x, self.y = old
            self.trip.reset()  # the stored route no longer starts here
            return False, 0.0
        return arrived and self.trip.reaches, left

    def _escape_point(
        self, ctx: WorldContext, x: float | None = None, y: float | None = None
    ) -> tuple[float, float]:
        """Truck: the road cell of its network piece at least retreat_clearance cells from the fire, nearest to it
        (else stay). Crew on foot or no road layer: the v1 rule (safest clear direction)."""
        if ctx.roads is None or x is not None:
            return super()._escape_point(ctx, x, y)
        ok = (ctx.roads.component == self._component(ctx)) & (
            ctx.fire_gap() >= self.cfg["retreat_clearance_cells"]
        )
        rows, cols = np.nonzero(ok)
        if rows.size == 0:
            return self.x, self.y
        r, c = cell_of(self.x, self.y, ctx.n_cells)
        i = int(np.argmin(np.hypot(rows - r, cols - c)))
        return cell_center(int(rows[i]), int(cols[i]))

    # ------------------------------------------------------------ the crew on foot
    def _walk(self, ctx: WorldContext, tx: float, ty: float, budget: float) -> tuple[bool, float]:
        """Walk the crew towards (tx, ty) over passable cells (walk router: land-cover walk factor × Tobler, never
        through burning cells). Returns (arrived, minutes left); a goal no walk reaches is never 'arrived'."""
        router = ctx.walk_router
        burning = ctx.fire.state == BURNING
        goal = router.cell_of(tx, ty)
        if goal != self.walk_goal or any(burning[router.cell_of(*w)] for w in self.walk_wps):
            self.walk_wps, self.walk_reaches = router.route((self.crew_x, self.crew_y), (tx, ty), burning)
            self.walk_goal = goal
        while self.walk_wps and budget > 1e-9:
            wx, wy = self.walk_wps[0]
            a, b = router.cell_of(self.crew_x, self.crew_y), router.cell_of(wx, wy)
            length = max(float(np.hypot(wx - self.crew_x, wy - self.crew_y)), 1.0)
            factor = router.step_speed(a, b, length) if a != b else float(router.factor[b])
            self.crew_x, self.crew_y, arrived, budget = step_towards(
                self.crew_x, self.crew_y, wx, wy, self.walk * max(factor, 0.05), budget
            )
            if arrived:
                self.walk_wps.pop(0)
        if self.walk_wps:
            return False, 0.0
        return self.walk_reaches, budget

    def _board(self, ctx: WorldContext, budget: float) -> float:
        """The crew walks back to the truck and gets in. Returns the minutes left (0 while still walking).
        If no walk reaches the truck (it stands on a bridge, the fire cut the way), the crew walks as close as it can
        and the truck drives to the road cell nearest to the crew; they board once within one cell of each other."""
        arrived, budget = self._walk(ctx, self.x, self.y, budget)
        near = float(np.hypot(self.crew_x - self.x, self.crew_y - self.y)) <= 1.5 * CELL_SIZE_M
        if arrived or near:
            self.crew_on_foot, self.walk_goal = False, None
            self.crew_x, self.crew_y = self.x, self.y
            return budget
        if not self.walk_wps and not self.walk_reaches:  # stuck short of the truck: the truck comes to the crew
            pick = self._park_near(ctx, cell_of(self.crew_x, self.crew_y, ctx.n_cells), 2 * ctx.n_cells)
            if pick is not None:
                self.park = pick
                self._go(ctx, *cell_center(*pick), budget, escaping=True)
        return 0.0

    def _crew_safety(self, ctx: WorldContext, budget: float) -> bool:
        """Safety rule for the crew on foot. True = it spent this minute moving away from the fire."""
        cx, cy = self.crew_x, self.crew_y
        dist = self._fire_distance_cells(ctx, cx, cy)
        if dist <= self.cfg["safety_radius_cells"]:
            self.retreating = True
        if not self.retreating:
            return False
        if dist >= self.cfg["retreat_clearance_cells"]:
            self.retreating = False
            return False
        truck_safe = self._fire_distance_cells(ctx) > self.cfg["safety_radius_cells"]
        if truck_safe:
            self._board(ctx, budget)
        else:
            self._walk(ctx, *self._escape_point(ctx, cx, cy), budget)
        self.status = UnitStatus.TRAVELING
        return True

    # ------------------------------------------------------------ LINE (crew on foot)
    def _line_park(self, ctx: WorldContext, cell: tuple[int, int]) -> tuple[int, int] | None:
        """The park cell for walking to line cell `cell`: a reachable road cell within the walk limit of it."""
        return self._park_near(ctx, cell, int(self.cfg["max_walk_m"] // CELL_SIZE_M))

    def _truck_within_walk(self, cell: tuple[int, int]) -> bool:
        x, y = cell_center(*cell)
        return float(np.hypot(x - self.x, y - self.y)) <= self.cfg["max_walk_m"]

    def _work_line(self, ctx: WorldContext, budget: float) -> float:
        """Cut the line on foot: park within walking distance, walk to the next cell, cut it, carry on."""
        if ctx.roads is None:
            return super()._work_line(ctx, budget)
        others = set(self._others(ctx, "line"))
        if not self.line_cells:
            self._plan_line(ctx)
            if others & set(self.line_cells):
                self.line_cells.reverse()  # another crew works this line: start from the other end (no stacking)
        while self.line_cells and (
            ctx.fire.state[self.line_cells[0]] not in (UNBURNED, WET) or self.line_cells[0] in others
        ):
            self.line_cells.pop(0)  # already burned / non-fuel / firebreak / the cell another crew is cutting: skip
        if not self.line_cells:
            self.status = UnitStatus.IDLE
            return 0.0
        cell = self.line_cells[0]
        self._claim(ctx, "line", cell)
        if self.crew_on_foot:
            if not self._truck_within_walk(cell):
                self.status = UnitStatus.TRAVELING  # back to the truck, which then moves closer
                return self._board(ctx, budget)
            arrived, budget = self._walk(ctx, *cell_center(*cell), budget)
            if not arrived:
                if not self.walk_wps:  # no walk reaches this cell (cliff, water, fire in the way): skip it
                    self.line_cells.pop(0)
                    self.walk_goal = None
                    return budget
                self.status = UnitStatus.TRAVELING
                return 0.0
            return self._cut(ctx, cell, budget)
        truck = self._truck_cell(ctx)
        parks = self._others(ctx, "park")
        free = truck is not None and all(
            max(abs(truck[0] - o[0]), abs(truck[1] - o[1])) >= self.cfg["park_gap_cells"] for o in parks
        )
        if free and ctx.roads.speed[truck] > 0 and self._truck_within_walk(cell):
            self.crew_on_foot, self.walk_goal = True, None  # get off here
            self.crew_x, self.crew_y = self.x, self.y
            self._claim(ctx, "park", truck)
            return budget
        park = self._line_park(ctx, cell)
        if park is None:
            self.line_cells.pop(0)  # no road within walking distance of this cell
            return budget
        self.park = park
        self._claim(ctx, "park", park)
        arrived, left = self._go(ctx, *cell_center(*park), budget)
        self.status = UnitStatus.TRAVELING
        return left if arrived else 0.0

    def _cut(self, ctx: WorldContext, cell: tuple[int, int], budget: float) -> float:
        """Cut line on `cell` at the hand-line rate of its fuel (the v1 rule); the crew stands on it."""
        row, col = cell
        rate = self.cfg["line_rate_m_per_min"].get(str(ctx.fuel_category[row, col]), 1.0)
        self.cut_progress_m += rate * budget
        self.status = UnitStatus.WORKING
        if self.cut_progress_m >= CELL_SIZE_M:
            leftover = (self.cut_progress_m - CELL_SIZE_M) / rate
            self.cut_progress_m = 0.0
            if ctx.fire.make_firebreak(row, col):
                x, y = cell_center(row, col)
                ctx.events.append({"type": "firebreak", "x": x, "y": y, "unit": self.uid})
            self.line_cells.pop(0)
            return leftover
        return 0.0

    # ------------------------------------------------------------ ATTACK (hose from the road)
    def _attack_target(self, ctx: WorldContext) -> tuple[int, int] | None:
        """Nearest burning cell in the sector that is not another engine's target area."""
        target = super()._attack_target(
            ctx, avoid=self._others(ctx, "target") if ctx.roads is not None else ()
        )
        if ctx.roads is not None:
            self._claim(ctx, "target", target)
        return target

    def _crowded(self, ctx: WorldContext) -> bool:
        """True if a lower-numbered engine stands within `park_gap_cells` of this truck (then this one moves on)."""
        truck = self._truck_cell(ctx)
        if truck is None:
            return False
        gap = self.cfg["park_gap_cells"]
        return any(
            uid < self.uid and c.get("park") is not None
            and max(abs(c["park"][0] - truck[0]), abs(c["park"][1] - truck[1])) < gap
            for uid, c in ctx.claims.items()
        )  # fmt: skip

    def _work_attack(self, ctx: WorldContext, budget: float) -> float:
        """The v1 ATTACK, but a truck that shares its spot with another engine first moves to a free park cell."""
        if ctx.roads is not None and self._crowded(ctx):
            target = self._attack_target(ctx)
            park = self._standoff_cell(ctx, target) if target is not None else None
            if park is not None:
                self._go(ctx, *cell_center(*park), budget)
                self.status = UnitStatus.TRAVELING
                return 0.0
        return super()._work_attack(ctx, budget)

    def _standoff_cell(self, ctx: WorldContext, target: tuple[int, int]) -> tuple[int, int] | None:
        """ATTACK: where to park (a road cell within hose reach); with roads off, the v1 standoff ring."""
        if ctx.roads is None:
            return super()._standoff_cell(ctx, target)
        self._claim(ctx, "park", None)  # its own old park cell does not block it
        self.park = self._park_near(ctx, target, int(self.cfg["hose_reach_cells"]))
        if self.park is None:
            # No reachable road within hose reach: wait at the reachable road cell nearest to the target (D100).
            self.park = self._park_near(ctx, target, max(ctx.n_cells, 1))
        self._claim(ctx, "park", self.park)
        return self.park

    # ------------------------------------------------------------ REFILL
    def _water_point(self, ctx: WorldContext) -> tuple[float, float]:
        """Roadside water points only (an engine fills from a hydrant / tank it can park at)."""
        if ctx.roads is None:
            return nearest_point(ctx.water_points_xy, self.x, self.y)
        points = ctx.engine_water_points_xy
        mine = self._component(ctx)
        reachable = [
            p for p in points
            if not on_map(*p, ctx.n_cells) or ctx.roads.component[cell_of(*p, ctx.n_cells)] == mine
        ]  # fmt: skip
        # One truck per hydrant when there is a choice: skip points another engine is parked at / heading to.
        parks = set(self._others(ctx, "park"))
        free = [p for p in reachable if not on_map(*p, ctx.n_cells) or cell_of(*p, ctx.n_cells) not in parks]
        pick = nearest_point(np.array(free or reachable or list(points)), self.x, self.y)
        if on_map(*pick, ctx.n_cells):
            self.park = cell_of(*pick, ctx.n_cells)
            self._claim(ctx, "park", self.park)
        return pick

    # ------------------------------------------------------------ main script
    def tick(self, ctx: WorldContext, dt_min: float = 1.0) -> None:
        if ctx.roads is None or not self.available(ctx.t_min):
            super().tick(ctx, dt_min)
            return
        ctx.claims[self.uid] = {}  # this minute's park / target / line cell, claimed below as they are used
        self._claim(ctx, "park", self._truck_cell(ctx))  # where the truck stands now (None off the map)
        budget = dt_min
        if self.crew_on_foot:
            if self._crew_safety(ctx, budget):
                self.busy_min += dt_min
                return
            if self.order_mode != CrewMode.LINE or self.refilling:
                budget = self._board(ctx, budget)
                if self.crew_on_foot:
                    self.status = UnitStatus.TRAVELING
                    self.busy_min += dt_min
                    return
        elif self._safety_retreat(ctx, budget):
            self.busy_min += dt_min
            return
        self._run_order(ctx, budget, dt_min)

    def check_caught(self, ctx: WorldContext) -> bool:
        """After the fire moves: are the people (on foot, or in the truck) in a burning cell?"""
        if self.injured or not self.available(ctx.t_min):
            return False
        x, y = self.crew_xy()
        if not on_map(x, y, ctx.n_cells):
            return False
        if ctx.fire.state[cell_of(x, y, ctx.n_cells)] == BURNING:
            self.injured = self.caught = True
            self.status = UnitStatus.GROUNDED
            ctx.events.append({"type": "caught", "x": x, "y": y, "unit": self.uid})
            return True
        return False

    def to_frame(self, mode_names: list[str]) -> dict:
        """Episode frame entry + `crew` (phase4_design §4): the crew's position while on foot, null while aboard."""
        frame = super().to_frame(mode_names)
        frame["crew"] = (
            {"x": round(self.crew_x, 1), "y": round(self.crew_y, 1), "on_foot": True}
            if self.crew_on_foot
            else None
        )
        return frame
