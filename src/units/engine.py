"""Fire engine script: a truck with a tank that drives on roads only, and its crew who walk out to cut line
(SIM-V2 Phase 4d, D100, D103).

Orders (sector, mode), as the v1 crew (src/units/crew.py) but tied to the road network:
  ATTACK  — hose attack on foot (Batch 1 Step 2, D136): the truck parks on a road cell within `hose_lay_m` of a
            NOZZLE CELL, the crew walks the hose out to it and sprays only cells within `nozzle_reach_cells` (1 = 30 m)
            of where it stands. The nozzle cell is next to the target, passable and not burning; next to flames it must
            be "in the black" (BURNED / FIREBREAK / non-fuel, a cell that cannot ignite), otherwise outside the safety
            zone. Without a road layer the v1 rule stays (spray from the truck, `hose_reach_cells`).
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

from src.contract import (
    CELL_SIZE_M,
    CellState,
    CrewMode,
    UnitStatus,
    UnitType,
    sector_bounds,
    sector_center_m,
)
from src.units.base import WorldContext, cell_center, cell_of, nearest_point, on_map
from src.units.crew import BURNING, UNBURNED, WET, Crew
from src.units.roaddrive import RoadTrip

# Cells that cannot ignite: a crew standing on one is "in the black" (safe from the fire spreading into its cell).
BLACK = (int(CellState.BURNED), int(CellState.FIREBREAK), int(CellState.NONFUEL))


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
        self.crew_trail: list[
            tuple[float, float]
        ] = []  # what the crew walked this minute (episode `crew.path`)
        self.walk_wps: list[tuple[float, float]] = []  # remaining walk route (cell centres)
        self.walk_goal: tuple[int, int] | None = None
        self.walk_reaches = True
        self._held = False  # the last drive was stopped by the safety zone
        self.intercepting = False  # the ATTACK target came from interception (reason "intercept")
        self._wait_for: tuple[int, int] | None = None  # target this truck waits for (no road in reach)
        self.nozzle: tuple[int, int] | None = None  # ATTACK on foot: the cell the crew sprays from (D136)
        self.boarded_this_minute = False
        self.refill_xy: tuple[float, float] | None = None  # the water point of the current refill trip

    def set_order(self, sector: int, mode: int) -> None:
        super().set_order(sector, mode)
        if self.order_changed:
            self.park = self.target = self.refill_xy = self.nozzle = None

    # ------------------------------------------------------------ positions
    def start_minute(self) -> None:
        """A new physics minute: the truck's path and the crew's walk start where they stand."""
        super().start_minute()
        self.crew_trail = [(self.crew_x, self.crew_y)]
        self.boarded_this_minute = (
            False  # a crew that boarded this minute gets off again next minute at the earliest
        )

    def _crew_mark(self) -> None:
        """Add the crew's current position to this minute's walk (skipped if it did not move)."""
        if not self.crew_trail or self.crew_trail[-1] != (self.crew_x, self.crew_y):
            self.crew_trail.append((self.crew_x, self.crew_y))

    def _reason(self) -> str:
        """Crew reasons + what only an engine does: held back by the fire, the crew on foot, interception."""
        reason = super()._reason()
        if reason in ("caught", "refill", "retreat"):
            return reason
        if self._held:
            return "held_by_fire"
        if self.crew_on_foot and self.status == UnitStatus.TRAVELING:
            return "crew_walking"
        if self.order_mode == CrewMode.ATTACK and self.status == UnitStatus.TRAVELING and self.intercepting:
            return "intercept"
        return reason

    def report(self, t_min: float) -> dict:
        """Crew report; on ATTACK the aim is the target cell (interception or nearest flames)."""
        out = super().report(t_min)
        if (
            out["reason"] != "turnout"
            and self.order_mode == CrewMode.ATTACK
            and not self.refilling
            and self.target
        ):
            tx, ty = cell_center(*self.target)
            out["target"] = [round(tx, 1), round(ty, 1)]
        return out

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
            and self._arrival_at(ctx, *cell_center(*self.park)) > self.cfg["retreat_arrival_min"]
            and free(self.park)
        ):
            return self.park
        r0, c0 = max(target[0] - reach, 0), max(target[1] - reach, 0)
        r1, c1 = target[0] + reach + 1, target[1] + reach + 1
        ok = (roads.component[r0:r1, c0:c1] == self._component(ctx)) & (fire_gap[r0:r1, c0:c1] > safety)
        if ctx.arrival_min is not None:  # 4e: nor where the fire will be within retreat_arrival_min
            ok &= ctx.arrival_min[r0:r1, c0:c1] > self.cfg["retreat_arrival_min"]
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
        old, n_points = (self.x, self.y), len(self.trail)
        # Plan around the fire's safety zone (not only the burning cells): a truck does not drive past flames that
        # can reach the road within a minute. Escaping, only burning cells are closed (it may start inside the zone).
        blocked = ctx.fire.state == BURNING if escaping else ctx.fire_gap() <= self.cfg["safety_radius_cells"]
        arrived, left = self.trip.drive(self, ctx.roads, blocked, tx, ty, budget)
        self._held = False
        if not escaping and self._fire_distance_cells(ctx) <= self.cfg["safety_radius_cells"]:
            self.back_to(old, n_points)
            self.trip.reset()  # the stored route no longer starts here
            self._held = True  # held back by the safety zone: WAITING (4e)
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
        if ctx.arrival_min is not None:
            ok &= ctx.arrival_min > self.cfg["retreat_arrival_min"]
        truck = self._truck_cell(ctx)
        if truck is not None and ctx.roads.speed[truck] > 0:
            # D136: only cells the truck can still DRIVE to without entering a burning cell, the soonest one (the
            # straight-line nearest one may lie behind the fire on a cut road: trucks sat there until caught).
            minutes = ctx.roads.minutes_from([truck], ctx.fire.state == BURNING)
            ok &= np.isfinite(minutes)
            rows, cols = np.nonzero(ok)
            if rows.size == 0:
                return self.x, self.y
            i = int(np.argmin(minutes[rows, cols]))
            return cell_center(int(rows[i]), int(cols[i]))
        rows, cols = np.nonzero(ok)
        if rows.size == 0:
            return self.x, self.y
        r, c = cell_of(self.x, self.y, ctx.n_cells)
        i = int(np.argmin(np.hypot(rows - r, cols - c)))
        return cell_center(int(rows[i]), int(cols[i]))

    def _shelter_in_black(self, ctx: WorldContext) -> bool:
        """Trapped (no road out): the crew gets out into an adjacent cell that cannot ignite (the black: BURNED /
        FIREBREAK / non-fuel, passable) and waits there — the black is the safety zone. True if it did."""
        if not on_map(self.x, self.y, ctx.n_cells):
            return False
        r, c = cell_of(self.x, self.y, ctx.n_cells)
        n, state, factor = ctx.n_cells, ctx.fire.state, ctx.walk_router.factor
        for dr in (0, -1, 1):
            for dc in (0, -1, 1):
                rr, cc = r + dr, c + dc
                if 0 <= rr < n and 0 <= cc < n and int(state[rr, cc]) in BLACK and factor[rr, cc] > 0:
                    self.crew_on_foot, self.walk_goal = True, None
                    self.crew_trail = [(self.x, self.y)]
                    self.crew_x, self.crew_y = cell_center(rr, cc)
                    self._crew_mark()
                    return True
        return False

    # ------------------------------------------------------------ the crew on foot
    def _walk(
        self, ctx: WorldContext, tx: float, ty: float, budget: float, black_only: bool = False
    ) -> tuple[bool, float]:
        """Walk the crew towards (tx, ty) over passable cells (walk router: land-cover walk factor × Tobler, never
        through burning cells). Returns (arrived, minutes left); a goal no walk reaches is never 'arrived'.
        `black_only` (ATTACK, D136): near the fire only through the black — unburned cells inside the safety zone are
        closed too, so the hose crew never walks along the flames on fuel that can still ignite."""
        router = ctx.walk_router
        burning = ctx.fire.state == BURNING
        if black_only:
            state = ctx.fire.state
            burnable = (state == UNBURNED) | (state == WET)
            near = ctx.local_arrival_min() <= self.cfg["retreat_arrival_min"]  # physics, not a fixed 2-cell ring
            burning = burning | (burnable & near)
        goal = router.cell_of(tx, ty)
        if goal != self.walk_goal or any(burning[router.cell_of(*w)] for w in self.walk_wps):
            self.walk_wps, self.walk_reaches = router.route((self.crew_x, self.crew_y), (tx, ty), burning)
            self.walk_goal = goal
            if black_only and not self.walk_reaches:
                self.walk_wps = []  # D136: no safe way all the way there: do not walk "as close as it can" to the fire
        while self.walk_wps and budget > 1e-9:
            wx, wy = self.walk_wps[0]
            a, b = router.cell_of(self.crew_x, self.crew_y), router.cell_of(wx, wy)
            length = max(float(np.hypot(wx - self.crew_x, wy - self.crew_y)), 1.0)
            factor = router.step_speed(a, b, length) if a != b else float(router.factor[b])
            self.crew_x, self.crew_y, arrived, budget = step_towards(
                self.crew_x, self.crew_y, wx, wy, self.walk * max(factor, 0.05), budget
            )
            self._crew_mark()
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
        if near and not arrived:
            # The last metres to the truck (its road cell may be one the walk router does not reach): walked straight
            # at walking speed with what is left of this minute, never skipped (D133: boarding used to snap the crew
            # up to 45 m onto the truck, faster than it walks). Not there yet: it boards next minute.
            self.crew_x, self.crew_y, arrived, budget = step_towards(
                self.crew_x, self.crew_y, self.x, self.y, self.walk, budget
            )
            self._crew_mark()
        if arrived:
            self.crew_on_foot, self.walk_goal = False, None
            self.crew_x, self.crew_y = self.x, self.y
            self.boarded_this_minute = True
            self._crew_mark()  # the walk of this minute ends at the truck (episode `crew`, on_foot false)
            return budget
        if (
            not near and not self.walk_wps and not self.walk_reaches
        ):  # stuck short of the truck: the truck comes to the crew
            pick = self._park_near(ctx, cell_of(self.crew_x, self.crew_y, ctx.n_cells), 2 * ctx.n_cells)
            if pick is not None:
                self.park = pick
                self._go(ctx, *cell_center(*pick), budget, escaping=True)
        return 0.0

    def _regroup(self, ctx: WorldContext, budget: float) -> float:
        """The crew on foot goes back to the truck only by a safe way (D136: through the black or away from the flames,
        `_walk(black_only=True)`). With no safe way, the crew walks away from the fire on its own and the truck drives
        clear by road; they meet again later (`_board`: the truck comes to the crew)."""
        self._walk(ctx, self.x, self.y, 0.0, black_only=True)  # plan only (no time spent)
        near = float(np.hypot(self.crew_x - self.x, self.crew_y - self.y)) <= 1.5 * CELL_SIZE_M
        if near or self.walk_wps:
            return self._board(ctx, budget)  # the planned safe route is kept (same goal), so it is the one walked
        self._go(ctx, *self._escape_point(ctx), budget, escaping=True)
        self._walk(ctx, *self._escape_point(ctx, self.crew_x, self.crew_y), budget)
        return 0.0

    def _crew_safety(self, ctx: WorldContext, budget: float) -> bool:
        """Safety rule for the crew on foot. True = it spent this minute moving away from the fire."""
        cx, cy = self.crew_x, self.crew_y
        if (
            self.order_mode == CrewMode.ATTACK
            and not self.retreating
            and on_map(cx, cy, ctx.n_cells)
            and int(ctx.fire.state[cell_of(cx, cy, ctx.n_cells)]) in BLACK
        ):
            return False  # D136: on the hose in the black, next to the flames on purpose (its cell cannot ignite)
        dist = self._fire_distance_cells(ctx, cx, cy)
        on = on_map(cx, cy, ctx.n_cells)
        soon = on and self._foot_arrival_at(ctx, cell_of(cx, cy, ctx.n_cells)) <= self.cfg["retreat_arrival_min"]
        hose = self.order_mode == CrewMode.ATTACK  # D136: the hose crew works next to slow edges on purpose
        if soon or (dist <= self.cfg["safety_radius_cells"] and not hose):
            self.retreating = True
        if not self.retreating:
            return False
        if not soon and (hose or dist >= self.cfg["retreat_clearance_cells"]):
            self.retreating = False
            return False
        truck_safe = self._fire_distance_cells(ctx) > self.cfg["safety_radius_cells"]
        if truck_safe:
            self._regroup(ctx, budget)
        else:
            self._walk(ctx, *self._escape_point(ctx, cx, cy), budget)
        self.status = UnitStatus.TRAVELING
        return True

    def _safety_retreat(self, ctx: WorldContext, budget: float = 1.0) -> bool:
        """The v1 safety rule for the truck with its crew aboard, plus 4e: also leave when the fire will reach the
        truck's cell within `retreat_arrival_min` (the 2-cell rule alone is too short for a fire up to 4 cells/min)."""
        if ctx.roads is None:
            return super()._safety_retreat(ctx, budget)
        dist = self._fire_distance_cells(ctx)
        truck = self._truck_cell(ctx)
        # D136: the earlier of the arrival map and the local physics estimate (the 60 m map is late next to a front)
        arrival = self._arrival_at(ctx, self.x, self.y) if truck is None else self._foot_arrival_at(ctx, truck)
        soon = arrival <= self.cfg["retreat_arrival_min"]
        if dist <= self.cfg["safety_radius_cells"] or soon:
            self.retreating = True
        if not self.retreating:
            return False
        if dist >= self.cfg["retreat_clearance_cells"] and not soon:
            self.retreating = False
            return False
        ex, ey = self._escape_point(ctx)
        if (ex, ey) == (self.x, self.y) and dist <= self.cfg["safety_radius_cells"] and self._shelter_in_black(ctx):
            self.status = UnitStatus.WAITING  # no road out: the crew shelters in the black next to the truck
            return True
        self._go(ctx, ex, ey, budget, escaping=True)
        self.status = UnitStatus.TRAVELING
        return True

    @staticmethod
    def _arrival_at(ctx: WorldContext, x: float, y: float) -> float:
        """Minutes until the fire reaches the cell at (x, y) (inf without an arrival map or off the map)."""
        if ctx.arrival_min is None or not on_map(x, y, ctx.n_cells):
            return np.inf
        return float(ctx.arrival_min[cell_of(x, y, ctx.n_cells)])

    @staticmethod
    def _foot_arrival_at(ctx: WorldContext, cell: tuple[int, int]) -> float:
        """For people on foot (D136): the earlier of the arrival map and the local physics estimate
        (`WorldContext.local_arrival_min`), so a crew is not fooled by the 60 m threat map next to a fast front."""
        local = float(ctx.local_arrival_min()[cell])
        return local if ctx.arrival_min is None else min(local, float(ctx.arrival_min[cell]))

    def _too_late(self, ctx: WorldContext, cell: tuple[int, int]) -> bool:
        """Interception for LINE (4e): the fire reaches `cell` before the crew could walk there, cut it and get clear
        (straight walk at the flat speed + cut time at the fuel's rate + `retreat_arrival_min`), so skip it."""
        if ctx.arrival_min is None:
            return False
        x, y = cell_center(*cell)
        cx, cy = self.crew_xy()
        rate = self.cfg["line_rate_m_per_min"].get(str(ctx.fuel_category[cell]), 1.0)
        need = np.hypot(x - cx, y - cy) / self.walk + CELL_SIZE_M / rate + self.cfg["retreat_arrival_min"]
        return float(ctx.arrival_min[cell]) < need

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
            ctx.fire.state[self.line_cells[0]] not in (UNBURNED, WET)
            or self.line_cells[0] in others
            or self._too_late(ctx, self.line_cells[0])
        ):
            self.line_cells.pop(
                0
            )  # burned / non-fuel / firebreak / another crew's cell / fire there first: skip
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
        if (
            free
            and ctx.roads.speed[truck] > 0
            and self._truck_within_walk(cell)
            and not self.boarded_this_minute
        ):
            self.crew_on_foot, self.walk_goal = True, None  # get off here
            self.crew_x, self.crew_y = self.x, self.y
            self.crew_trail = [(self.x, self.y)]  # the walk starts at the truck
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
    def _drive_eta_min(self, x, y):
        """Rough minutes until the truck can spray at points (x, y): straight distance at an effective road speed
        (detours included, `intercept_drive_kmh` 🔴) + hose set-up time (`setup_min` 🔴). Cheap on purpose: it only ranks
        candidate targets; the real drive is the road route."""
        speed = self.cfg["intercept_drive_kmh"] * 1000.0 / 60.0
        eta = np.hypot(x - self.x, y - self.y) / speed + self.cfg["setup_min"]
        if "hose_lay_m" in self.cfg:  # D136: the crew walks the hose out and back, and keeps the retreat margin
            eta = eta + 2.0 * self.cfg["hose_lay_m"] / self.walk + self.cfg["retreat_arrival_min"]
        return eta

    def _intercept_target(self, ctx: WorldContext) -> tuple[int, int] | None:
        """Interception (Phase 4e, D106): the unburned cell of the sector the fire reaches soonest but not before the
        truck can be there (arrival >= ETA), away from the other engines' targets. Kept while it still qualifies, so
        the engine does not hop between equal cells; re-checked every minute."""
        if ctx.arrival_min is None:
            return None
        r0, r1, c0, c1 = sector_bounds(self.order_sector, ctx.n_cells)
        t = self.target
        if (
            t is not None
            and r0 <= t[0] < r1 and c0 <= t[1] < c1
            and ctx.fire.state[t] == UNBURNED  # once wetted, the next cell ahead becomes the target
            and ctx.arrival_min[t] >= self._drive_eta_min(*cell_center(*t))
        ):  # fmt: skip
            return t
        arrival = ctx.arrival_min[r0:r1, c0:c1]
        rows, cols = np.nonzero((ctx.fire.state[r0:r1, c0:c1] == UNBURNED) & np.isfinite(arrival))
        if rows.size == 0:
            return None
        arr = arrival[rows, cols]
        rows, cols = rows + r0, cols + c0
        ok = arr >= self._drive_eta_min((cols + 0.5) * CELL_SIZE_M, (rows + 0.5) * CELL_SIZE_M)
        gap = self.cfg["target_gap_cells"]
        for o in self._others(ctx, "target"):
            ok &= np.maximum(np.abs(rows - o[0]), np.abs(cols - o[1])) >= gap
        if not ok.any():
            return None
        rows, cols, arr = rows[ok], cols[ok], arr[ok]
        near = (
            arr <= arr.min() + self.cfg["intercept_tie_min"]
        )  # about equally urgent: the one nearest the truck
        rows, cols = rows[near], cols[near]
        x, y = (cols + 0.5) * CELL_SIZE_M, (rows + 0.5) * CELL_SIZE_M
        i = int(np.argmin(np.hypot(x - self.x, y - self.y)))
        return int(rows[i]), int(cols[i])

    def _attack_target(self, ctx: WorldContext) -> tuple[int, int] | None:
        """Where to work: the interception cell (4e), else the nearest burning cell of the sector away from the other
        engines' targets (4d)."""
        if ctx.roads is None:
            return super()._attack_target(ctx)
        intercept = self._intercept_target(ctx)
        self.intercepting = intercept is not None
        target = intercept or super()._attack_target(ctx, avoid=self._others(ctx, "target"))
        self.target = target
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

    def _spray_cell(self, ctx: WorldContext, target: tuple[int, int]) -> tuple[int, int] | None:
        """What the nozzle hits this minute from where the crew stands (D136): a burning cell of the sector within
        `nozzle_reach_cells` (direct attack: put out what burns), else the target if within reach and still UNBURNED
        (pre-wet it). Never a BURNED / WET cell. None while the crew is not on foot at the nozzle."""
        if not self.crew_on_foot or not on_map(self.crew_x, self.crew_y, ctx.n_cells):
            return None
        crew = cell_of(self.crew_x, self.crew_y, ctx.n_cells)
        reach = int(self.cfg["nozzle_reach_cells"])
        r0, r1, c0, c1 = sector_bounds(self.order_sector, ctx.n_cells)
        lo_r, lo_c = max(crew[0] - reach, r0), max(crew[1] - reach, c0)
        hi_r, hi_c = min(crew[0] + reach + 1, r1), min(crew[1] + reach + 1, c1)
        if lo_r < hi_r and lo_c < hi_c:
            rows, cols = np.nonzero(ctx.fire.state[lo_r:hi_r, lo_c:hi_c] == BURNING)
            if rows.size:
                i = int(np.argmin(np.hypot(rows + lo_r - target[0], cols + lo_c - target[1])))
                return int(rows[i] + lo_r), int(cols[i] + lo_c)
        in_reach = max(abs(target[0] - crew[0]), abs(target[1] - crew[1])) <= reach
        if in_reach and ctx.fire.state[target] == UNBURNED:
            return target
        return None

    def _hose_cells(self) -> int:
        """The hose lay in cells (straight line truck → nozzle)."""
        return max(int(self.cfg["hose_lay_m"] // CELL_SIZE_M), 1)

    def _safe_to_stand(self, ctx: WorldContext, cell: tuple[int, int], direct: bool = False) -> bool:
        """A crew may stand on `cell` for ATTACK: in the black, or outside the safety zone with the fire not due there
        within `retreat_arrival_min` (the same rules that make it retreat, so it does not pick a cell it must leave)."""
        if int(ctx.fire.state[cell]) in BLACK:
            return True
        if direct:
            # Direct attack on a slow edge (flank / heel): the crew may stand next to the flames when the fire needs more
            # than the retreat margin to reach its cell (rate of spread toward it ≲ 30 m / margin: low intensity).
            return self._foot_arrival_at(ctx, cell) > self.cfg["retreat_arrival_min"]
        if ctx.fire_gap()[cell] <= self.cfg["safety_radius_cells"]:
            return False
        # Pre-wetting ahead: time to walk the hose out and back (at most the hose lay, flat speed) + the retreat margin,
        # the same idea as LINE's `_too_late`, so the crew is never sent to a cell the fire reaches while still out there.
        need = 2.0 * self.cfg["hose_lay_m"] / self.walk + self.cfg["retreat_arrival_min"]
        return self._foot_arrival_at(ctx, cell) > need

    def _nozzle_pick(self, ctx: WorldContext, target: tuple[int, int]):
        """(nozzle cell, park cell) for `target`, or None. Nozzle: a cell next to the target (Chebyshev 1, inside the
        window), passable on foot, not burning, safe to stand on, not another crew's nozzle; in the black first, then
        the one the fire reaches last, then nearest the truck. Park: a reachable road cell within the hose lay of it."""
        state, factor, n = ctx.fire.state, ctx.walk_router.factor, ctx.n_cells
        others = set(self._others(ctx, "nozzle"))
        if (
            self.nozzle is not None
            and max(abs(self.nozzle[0] - target[0]), abs(self.nozzle[1] - target[1])) == 1
        ):
            keep = [
                self.nozzle
            ]  # keep the current nozzle while it still qualifies (no hopping between equal cells)
        else:
            keep = []
        cands = keep + [
            (target[0] + dr, target[1] + dc)
            for dr in (-1, 0, 1)
            for dc in (-1, 0, 1)
            if (dr or dc) and 0 <= target[0] + dr < n and 0 <= target[1] + dc < n
        ]
        tx, ty = self.x, self.y
        scored = []
        for cell in cands:
            if (
                state[cell] == BURNING
                or factor[cell] <= 0
                or cell in others
                or not self._safe_to_stand(ctx, cell, direct=bool(state[target] == BURNING))
            ):
                continue
            black = int(state[cell]) in BLACK
            arrival = np.inf if ctx.arrival_min is None else float(ctx.arrival_min[cell])
            cx, cy = cell_center(*cell)
            scored.append((cell != self.nozzle, not black, -arrival, float(np.hypot(cx - tx, cy - ty)), cell))
        # Strong wind (spotting, crown runs; no estimate predicts embers): roadside attack only — the crew stays by the
        # truck, so the nozzle cell must itself be the road cell the truck parks on (D136, `foot_attack_max_wind_mps`).
        roadside = ctx.fire.wind_speed_mps >= self.cfg["foot_attack_max_wind_mps"]
        for *_, cell in sorted(scored):
            park = self._park_near(ctx, cell, 0 if roadside else self._hose_cells())
            if park is not None:
                return cell, park
        return None

    def _direct_attack(self, ctx: WorldContext):
        """(burning target, (nozzle, park)) for direct attack, or (None, None) (D136). Putting a cell out is final
        (D135) while pre-wetting only delays, so engines first look for a burning cell of the sector with a safe nozzle
        next to it (a slow edge, or the black): the current target if it still qualifies, else the
        `direct_attack_candidates` burning cells nearest to the truck, away from the other engines' targets."""
        state = ctx.fire.state
        t = self.target
        if t is not None and state[t] == BURNING and not self.intercepting:
            pick = self._nozzle_pick(ctx, t)
            if pick is not None:
                return t, pick
        r0, r1, c0, c1 = sector_bounds(self.order_sector, ctx.n_cells)
        rows, cols = np.nonzero(state[r0:r1, c0:c1] == BURNING)
        if rows.size == 0:
            return None, None
        rows, cols = rows + r0, cols + c0
        gap = self.cfg["target_gap_cells"]
        ok = np.ones(rows.size, bool)
        for o in self._others(ctx, "target"):
            ok &= np.maximum(np.abs(rows - o[0]), np.abs(cols - o[1])) >= gap
        rows, cols = rows[ok], cols[ok]
        # Aim where the fire is heading (Charbel 2026-11-08): the burning edge nearest the interception cell (the cell
        # the fire reaches soonest after the crew could be there); without one, the edge nearest the truck.
        saved = self.target
        self.target = None if self.intercepting else saved  # do not keep a direct-attack target as the aim
        aim = self._intercept_target(ctx)
        self.target = saved
        ax, ay = cell_center(*aim) if aim is not None else (self.x, self.y)
        x, y = (cols + 0.5) * CELL_SIZE_M, (rows + 0.5) * CELL_SIZE_M
        for i in np.argsort(np.hypot(x - ax, y - ay))[: int(self.cfg["direct_attack_candidates"])]:
            cell = (int(rows[i]), int(cols[i]))
            pick = self._nozzle_pick(ctx, cell)
            if pick is not None:
                return cell, pick
        return None, None

    def _work_attack(self, ctx: WorldContext, budget: float) -> float:
        """ATTACK with roads (D136): pick the target (interception, else nearest flames), a nozzle cell next to it and
        a road cell within the hose lay; drive there, the crew walks the hose out and sprays from the nozzle. No nozzle
        possible: the crew boards and the truck WAITS at the reachable road cell nearest to the target (D100)."""
        if ctx.roads is None:
            return super()._work_attack(ctx, budget)
        target, pick = self._direct_attack(ctx)
        if pick is None:  # no burning edge the crew can safely reach: interception (pre-wet ahead, 4e)
            target = self._attack_target(ctx)
            pick = None if target is None else self._nozzle_pick(ctx, target)
        else:
            self.target, self.intercepting = target, False
            self._claim(ctx, "target", target)
        if pick is None:
            self.nozzle = None
            self._claim(ctx, "nozzle", None)
            if self.crew_on_foot:
                self.status = UnitStatus.TRAVELING
                return self._board(ctx, budget)
            if target is None:  # nothing in the sector yet: drive towards it and wait there
                arrived, _ = self._go(ctx, *sector_center_m(self.order_sector, ctx.n_cells), budget)
                self.status = UnitStatus.WAITING if arrived else UnitStatus.TRAVELING
                return 0.0
            park = self._standoff_cell(ctx, target)
            if park is None:
                self.status = UnitStatus.WAITING
                return 0.0
            arrived, _ = self._go(ctx, *cell_center(*park), budget)
            self.status = UnitStatus.WAITING if arrived or self._held else UnitStatus.TRAVELING
            return 0.0
        nozzle, park = pick
        self.nozzle = nozzle
        self._claim(ctx, "nozzle", nozzle)
        nx, ny = cell_center(*nozzle)
        if self.crew_on_foot:
            if self._truck_threatened(ctx):
                self.status = UnitStatus.TRAVELING  # the fire is closing in on the truck: drop the hose, regroup now
                return self._regroup(ctx, budget)
            if float(np.hypot(nx - self.x, ny - self.y)) > self.cfg["hose_lay_m"] + CELL_SIZE_M:
                self.status = (
                    UnitStatus.TRAVELING
                )  # the hose does not reach: back to the truck, which moves closer
                return self._board(ctx, budget)
            if cell_of(self.crew_x, self.crew_y, ctx.n_cells) != nozzle:
                arrived, budget = self._walk(ctx, nx, ny, budget, black_only=True)
                if not arrived:
                    if (
                        not self.walk_wps
                    ):  # no walk reaches it (fire or cliff in the way): try another next minute
                        self.nozzle, self.walk_goal = None, None
                    self.status = UnitStatus.TRAVELING
                    return 0.0
            return self._spray(ctx, target, budget)
        truck = self._truck_cell(ctx)
        if (
            truck is not None
            and truck == park
            and not self._crowded(ctx)
            and ctx.roads.speed[truck] > 0
            and not self.boarded_this_minute  # the ride and the walk of one minute are recorded apart (one crew path)
        ):
            self.crew_on_foot, self.walk_goal = True, None  # parked: the crew gets off with the hose
            self.crew_x, self.crew_y = self.x, self.y
            self.crew_trail = [(self.x, self.y)]
            return budget
        self.park = park
        self._claim(ctx, "park", park)
        arrived, left = self._go(ctx, *cell_center(*park), budget)
        self.status = UnitStatus.WAITING if self._held else UnitStatus.TRAVELING
        return left if arrived else 0.0

    def _truck_threatened(self, ctx: WorldContext) -> bool:
        """While the crew is out on the hose (D136): the fire is inside the truck's safety zone, or could reach the
        truck before the crew has walked back to it plus the retreat margin (local physics estimate). Then the crew
        comes back first, so the truck can still leave by road."""
        truck = self._truck_cell(ctx)
        if truck is None:
            return False
        if ctx.fire_gap()[truck] <= self.cfg["safety_radius_cells"]:
            return True
        walk_back = float(np.hypot(self.crew_x - self.x, self.crew_y - self.y)) / self.walk
        return self._foot_arrival_at(ctx, truck) <= self.cfg["retreat_arrival_min"] + walk_back

    def _spray(self, ctx: WorldContext, target: tuple[int, int], budget: float) -> float:
        """One minute of hose work from the nozzle cell: water on the spray cell, or WAIT if nothing is in reach."""
        cell = self._spray_cell(ctx, target)
        if cell is None:
            self.status = UnitStatus.WAITING
            return 0.0
        litres = self.cfg["water_per_cell_L"]
        if self.water_L < litres:
            self.refilling = True  # the tank is in the truck: the crew walks back, then the truck refills
            return budget
        ctx.fire.apply_water(*cell, litres=litres * self.cfg["delivery_efficiency"], by=self.uid)
        x, y = cell_center(*cell)
        ctx.events.append(
            {"type": "spray", "x": x, "y": y, "liters": litres, "unit": self.uid}
        )  # crew: frame `crew`
        self.water_L -= litres
        ctx.water_used_L += litres
        self.status = UnitStatus.WORKING
        return 0.0

    def _standoff_cell(self, ctx: WorldContext, target: tuple[int, int]) -> tuple[int, int] | None:
        """ATTACK: where to park (a road cell within hose reach); with roads off, the v1 standoff ring."""
        if ctx.roads is None:
            return super()._standoff_cell(ctx, target)
        self._claim(ctx, "park", None)  # its own old park cell does not block it
        if self._wait_for == target and self.park is not None:
            # Already waiting for this target (no road within reach): keep the spot, no whole-window search per minute.
            self._claim(ctx, "park", self.park)
            return self.park
        self.park = self._park_near(ctx, target, self._hose_cells())
        self._wait_for = None
        if self.park is None:
            # No reachable road within hose reach: wait at the reachable road cell nearest to the target (D100).
            self.park = self._park_near(ctx, target, max(ctx.n_cells, 1))
            self._wait_for = target
        self._claim(ctx, "park", self.park)
        return self.park

    # ------------------------------------------------------------ REFILL
    def _water_point(self, ctx: WorldContext) -> tuple[float, float]:
        """Roadside water points only (an engine fills from a hydrant / tank it can park at), on its own piece of the
        network, one truck per hydrant when there is a choice. Chosen once per refill trip (kept in `refill_xy`)."""
        if ctx.roads is None:
            return nearest_point(ctx.water_points_xy, self.x, self.y)
        if self.refill_xy is not None:
            self._claim(ctx, "park", self.park)
            return self.refill_xy
        points = ctx.engine_water_points_xy
        size = ctx.n_cells * CELL_SIZE_M
        inside = (points[:, 0] >= 0) & (points[:, 0] < size) & (points[:, 1] >= 0) & (points[:, 1] < size)
        rows = np.clip((points[:, 1] // CELL_SIZE_M).astype(int), 0, ctx.n_cells - 1)
        cols = np.clip((points[:, 0] // CELL_SIZE_M).astype(int), 0, ctx.n_cells - 1)
        reachable = ~inside | (ctx.roads.component[rows, cols] == self._component(ctx))
        parks = self._others(ctx, "park")
        taken = np.array(
            [inside[i] and (int(rows[i]), int(cols[i])) in parks for i in range(len(points))], bool
        )
        for ok in (reachable & ~taken, reachable, np.ones(len(points), bool)):
            if ok.any():
                break
        d = np.where(ok, np.hypot(points[:, 0] - self.x, points[:, 1] - self.y), np.inf)
        i = int(np.argmin(d))
        self.refill_xy = (float(points[i, 0]), float(points[i, 1]))
        if inside[i]:
            self.park = (int(rows[i]), int(cols[i]))
            self._claim(ctx, "park", self.park)
        return self.refill_xy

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
            if (
                self.order_mode not in (CrewMode.LINE, CrewMode.ATTACK) or self.refilling
            ):  # ATTACK: on the hose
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
            self.status = UnitStatus.CAUGHT
            ctx.events.append({"type": "caught", "x": x, "y": y, "unit": self.uid})
            return True
        return False

    def to_frame(self, mode_names: list[str]) -> dict:
        """Episode frame entry + `crew` (phase4_design §4): the crew's position while on foot, null while aboard."""
        frame = super().to_frame(mode_names)
        if self.crew_on_foot:
            self._crew_mark()
        walked = [[round(px, 1), round(py, 1)] for px, py in self.crew_trail]
        if self.crew_on_foot or len(walked) > 1:  # on foot, or boarded this minute after a walk back
            end = walked[-1]
            frame["crew"] = {"x": end[0], "y": end[1], "on_foot": self.crew_on_foot, "path": walked}
        else:
            frame["crew"] = None  # aboard the whole minute: drawn at the truck
        return frame
