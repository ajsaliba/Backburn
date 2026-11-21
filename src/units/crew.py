"""Engine crew script: people + a truck with a water tank (PROJECT.md §5.4).

Orders (sector, mode):
  LINE    — indirect attack: cut a firebreak along the edge of the sector that faces the fire,
            one cell at a time, at the hand-line production rate of the cell's fuel
  ATTACK  — direct attack: spray water on the nearest burning/edge cell within hose reach,
            200 L per cell, ~1 cell/min; auto-refill when the tank is empty
  REFILL  — drive to the nearest water point, fill (10 min), wait there
  RETREAT — go back to the staging point and wait
Automatic, whatever the order:
  - safety: if fire is within 2 cells, move away until it is ≥ 5 cells away, then resume
            (towards the clear direction farthest from any fire, never through burning cells)
  - works at night
Movement is terrain-limited: truck speed (driving to the sector) or walking speed (along the
line), both multiplied by Tobler's slope factor. The truck follows an A* route over passable
terrain (no water, cliffs, village cores or burning cells — src/units/pathing.py); the crew walks
the last few cells where the truck cannot go.
"""

from __future__ import annotations

import numpy as np

from src.contract import CELL_SIZE_M, CrewMode, UnitStatus, UnitType, sector_bounds, sector_center_m
from src.units.base import Unit, WorldContext, cell_center, cell_of, nearest_point, on_map, tobler_factor

UNBURNED, BURNING, BURNED, WET = 0, 1, 2, 3


class Crew(Unit):
    unit_type = UnitType.ENGINE  # v1 name: crew
    n_modes = 4
    config_key = "crew"
    ground_crew = True

    def stand_down_only(self, night: bool) -> bool:
        """A crew caught by the fire takes no more orders (masked to RETREAT)."""
        return self.injured

    def __init__(
        self, slot: int, index_of_type: int, cfg: dict, arrive_min: float, staging_xy: tuple[float, float]
    ):
        super().__init__(slot, index_of_type, cfg, arrive_min, *staging_xy)
        self.capacity_L = cfg["tank_L"]
        self.water_L = cfg["tank_L"]
        self.walk = cfg["walk_speed_kmh"] * 1000.0 / 60.0  # m/min
        self.drive = cfg["drive_speed_kmh"] * 1000.0 / 60.0
        self.line_cells: list[tuple[int, int]] = []  # remaining cells to cut for the LINE order
        self.cut_progress_m = 0.0
        self.filling_left = 0.0
        self.refilling = False  # True while on an (auto-)refill trip
        self.refill_xy: tuple[float, float] | None = None  # engine (4d): water point of the current trip
        self.retreating = False
        self.caught = False
        self.waypoints: list[tuple[float, float]] = []  # remaining truck route (cell centres)
        self.route_goal: tuple[int, int] | None = None  # goal cell the route was planned for
        self.route_reaches = True  # False if the truck cannot reach the goal cell

    def default_mode(self) -> int:
        return int(CrewMode.RETREAT)

    def line_rate(self, category: str) -> float:
        """Metres of line this crew cuts per minute in a fuel category (G1, D148): the NWCG per-person rate × the
        crew's size. A category without a rate (non-fuel) gets the slowest listed rate; such cells are never cut."""
        per_person = self.cfg["line_rate_per_person_m_per_min"]
        return float(per_person.get(str(category), min(per_person.values()))) * float(self.cfg["crew_size"])

    def _mode_name(self) -> str:
        """The current order's name in lower case (each crew type has its own list of modes)."""
        return CrewMode(self.order_mode).name.lower()

    def _reason(self) -> str:
        """Reason code from the crew's state (format v2 `reason`): caught, refill trip, retreat, or the order at work."""
        if self.caught:
            return "caught"
        if self.refilling or self.status == UnitStatus.REFILLING:
            return "refill"
        if self.retreating:
            return "retreat"
        mode = self._mode_name()
        if self.status == UnitStatus.WORKING:
            return {"line": "cut_line", "attack": "spray"}.get(mode, mode)
        if self.status == UnitStatus.TRAVELING:
            return "to_staging" if mode == "retreat" else f"to_{mode}"  # RETREAT order = drive to staging
        return self.status.name.lower()

    def report(self, t_min: float) -> dict:
        """Base report with the crew's reason; aim = the water point on a refill trip, else the next line cell."""
        if self.refilling and self.refill_xy is not None:
            self.aim = self.refill_xy
        elif self.order_mode == CrewMode.LINE and self.line_cells:
            self.aim = cell_center(*self.line_cells[0])
        else:
            self.aim = None
        self.reason = self._reason()
        return super().report(t_min)

    def set_order(self, sector: int, mode: int) -> None:
        super().set_order(sector, mode)
        if self.order_changed:
            self.line_cells = []

    # ------------------------------------------------------------ movement
    def _go(
        self, ctx: WorldContext, tx: float, ty: float, budget: float, escaping: bool = False
    ) -> tuple[bool, float]:
        """Drive (far) or walk (within 3 cells), slowed by slope along the direction of travel.

        Crews never move *into* the safety zone: if a move would end within the safety radius of
        a burning cell, they stop where they are and wait (unless they are escaping).
        """
        far = np.hypot(tx - self.x, ty - self.y) > 3 * CELL_SIZE_M
        old, n_points = (self.x, self.y), len(self.trail)
        if (
            far
            and not escaping
            and ctx.router is not None
            and on_map(self.x, self.y, ctx.n_cells)
            and on_map(tx, ty, ctx.n_cells)
        ):
            arrived, left = self._drive_route(ctx, tx, ty, budget)
        else:
            self.route_goal = None  # walking / escaping moves the crew off any planned route
            speed = (self.drive if far else self.walk) * tobler_factor(
                ctx, self.x, self.y, self.heading_to(tx, ty)
            )
            arrived, left = self.move_towards(tx, ty, speed, budget)
        if not escaping and self._fire_distance_cells(ctx) <= self.cfg["safety_radius_cells"]:
            self.back_to(old, n_points)
            return False, 0.0
        return arrived, left

    def _drive_route(self, ctx: WorldContext, tx: float, ty: float, budget: float) -> tuple[bool, float]:
        """Drive the truck along an A* route over passable terrain (src/units/pathing.py).

        The route is planned once per goal cell and re-planned only if fire now blocks it. If the
        goal cannot be reached by truck (cliff, water, village core), the truck parks at the closest
        reachable cell and the crew walks the rest, up to `max_walk_cells`; further than that the
        order cannot be carried out and the crew waits there.
        """
        router = ctx.router
        burning = ctx.fire.state == BURNING
        goal_cell = router.cell_of(tx, ty)
        blocked = any(burning[router.cell_of(*w)] for w in self.waypoints)
        if goal_cell != self.route_goal or blocked:
            self.waypoints, self.route_reaches = router.route((self.x, self.y), (tx, ty), burning)
            self.route_goal = goal_cell
        while self.waypoints and budget > 1e-9:
            wx, wy = self.waypoints[0]
            a, b = router.cell_of(self.x, self.y), router.cell_of(wx, wy)
            length = max(float(np.hypot(wx - self.x, wy - self.y)), 1.0)
            factor = router.step_speed(a, b, length) if a != b else float(router.factor[b])
            arrived, budget = self.move_towards(wx, wy, self.drive * max(factor, 0.05), budget)
            if arrived:
                self.waypoints.pop(0)
        if self.waypoints:
            return False, 0.0
        if self.route_reaches:
            return True, budget
        # Truck parked as close as it can get: walk the rest if it is close enough.
        if np.hypot(tx - self.x, ty - self.y) <= self.cfg["max_walk_cells"] * CELL_SIZE_M:
            speed = self.walk * tobler_factor(ctx, self.x, self.y, self.heading_to(tx, ty))
            return self.move_towards(tx, ty, speed, budget)
        return False, 0.0

    def _fire_distance_cells(
        self, ctx: WorldContext, x: float | None = None, y: float | None = None
    ) -> float:
        """Chebyshev distance (cells) from the crew (or from (x, y)) to the nearest burning cell (inf if none/off-map)."""
        x, y = (self.x, self.y) if x is None else (x, y)
        if not on_map(x, y, ctx.n_cells):
            return np.inf
        r, c = cell_of(x, y, ctx.n_cells)
        k = self.cfg["retreat_clearance_cells"] + 1  # only look in a small box around the crew
        top, left = max(r - k, 0), max(c - k, 0)
        rows, cols = np.nonzero(ctx.fire.state[top : r + k + 1, left : c + k + 1] == BURNING)
        if rows.size == 0:
            return np.inf
        return float(np.maximum(np.abs(rows + top - r), np.abs(cols + left - c)).min())

    def _escape_point(
        self, ctx: WorldContext, x: float | None = None, y: float | None = None
    ) -> tuple[float, float]:
        """The safest point `retreat_clearance + 1` cells away from the crew (or from (x, y)), checked in
        `escape_directions` directions.

        A direction is rejected if its straight path crosses a burning cell; of the rest, the end point
        farthest (Chebyshev, cells) from any burning cell wins. Why: running straight away from the
        NEAREST burning cell (the old rule, kept as the fallback) can lead into another part of the
        fire. Seen in testing (2026-10-15): crews retreated onto already-burning cells and were caught.
        Off-window cells are never burning, so a crew there is safe and drives back once clear.
        """
        x0, y0 = (self.x, self.y) if x is None else (x, y)
        burning = ctx.fire.state == BURNING
        rows, cols = np.nonzero(burning)
        n_dir = int(self.cfg["escape_directions"])
        n_cells = self.cfg["retreat_clearance_cells"] + 1
        steps = np.linspace(0.0, 1.0, 2 * n_cells + 1)[1:]  # check the path every half cell
        best, best_gap = None, -1.0
        for angle in np.arange(n_dir) * (2.0 * np.pi / n_dir):
            # The end point may lie outside the W×W window: the terrain goes on there (a crew cornered
            # at the window edge was caught in testing). Only the on-window part of the path is checked.
            tx = x0 + np.cos(angle) * n_cells * CELL_SIZE_M
            ty = y0 + np.sin(angle) * n_cells * CELL_SIZE_M
            path_r = ((y0 + (ty - y0) * steps) // CELL_SIZE_M).astype(int)
            path_c = ((x0 + (tx - x0) * steps) // CELL_SIZE_M).astype(int)
            inside = (path_r >= 0) & (path_r < ctx.fire.h) & (path_c >= 0) & (path_c < ctx.fire.w)
            if burning[path_r[inside], path_c[inside]].any():
                continue  # this way runs through the fire
            er, ec = int(ty // CELL_SIZE_M), int(tx // CELL_SIZE_M)  # not clipped: may be off the window
            gap = float(np.maximum(np.abs(rows - er), np.abs(cols - ec)).min())
            if gap > best_gap:
                best, best_gap = (float(tx), float(ty)), gap
        return best if best is not None else self._away_from_nearest(ctx, rows, cols, x0, y0)

    def _away_from_nearest(
        self,
        ctx: WorldContext,
        rows: np.ndarray,
        cols: np.ndarray,
        x0: float | None = None,
        y0: float | None = None,
    ) -> tuple[float, float]:
        """Fallback escape (every direction crosses fire): straight away from the nearest burning cell."""
        x0, y0 = (self.x, self.y) if x0 is None else (x0, y0)
        r, c = cell_of(x0, y0, ctx.n_cells)
        d2 = (rows - r) ** 2 + (cols - c) ** 2
        i = int(np.argmin(d2))
        fx, fy = cell_center(int(rows[i]), int(cols[i]))
        away = np.array([x0 - fx, y0 - fy])
        norm = np.linalg.norm(away)
        away = away / norm if norm > 0 else np.array([0.0, 1.0])
        dist = (self.cfg["retreat_clearance_cells"] + 1) * CELL_SIZE_M
        size = ctx.fire.w * CELL_SIZE_M
        tx, ty = (
            np.clip(x0 + away[0] * dist, 15, size - 15),
            np.clip(y0 + away[1] * dist, 15, size - 15),
        )
        return float(tx), float(ty)

    # ------------------------------------------------------------ LINE
    def _plan_line(self, ctx: WorldContext) -> None:
        """Cells along the sector edge that faces the fire, nearest end first (§5.4 LINE)."""
        r0, r1, c0, c1 = sector_bounds(self.order_sector, ctx.n_cells)
        rows, cols = np.nonzero(ctx.fire.state == BURNING)
        if rows.size == 0:
            self.line_cells = []
            return
        dr = rows.mean() - (r0 + r1) / 2
        dc = cols.mean() - (c0 + c1) / 2
        if abs(dr) >= abs(dc):
            edge_row = r0 if dr < 0 else r1 - 1
            cells = [(edge_row, c) for c in range(c0, c1)]
        else:
            edge_col = c0 if dc < 0 else c1 - 1
            cells = [(r, edge_col) for r in range(r0, r1)]
        cr, cc = cell_of(self.x, self.y, ctx.n_cells)
        if (cells[-1][0] - cr) ** 2 + (cells[-1][1] - cc) ** 2 < (cells[0][0] - cr) ** 2 + (
            cells[0][1] - cc
        ) ** 2:
            cells.reverse()
        self.line_cells = cells

    def _work_line(self, ctx: WorldContext, budget: float) -> float:
        if not self.line_cells:
            self._plan_line(ctx)
        while self.line_cells and ctx.fire.state[self.line_cells[0]] not in (UNBURNED, WET):
            self.line_cells.pop(0)  # already burned / non-fuel / firebreak: skip
        if not self.line_cells:
            self.status = UnitStatus.IDLE
            return 0.0
        row, col = self.line_cells[0]
        arrived, budget = self._go(ctx, *cell_center(row, col), budget)
        if not arrived:
            self.status = UnitStatus.TRAVELING
            return 0.0
        rate = self.line_rate(ctx.fuel_category[row, col])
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

    # ------------------------------------------------------------ ATTACK
    def _attack_target(
        self, ctx: WorldContext, avoid=(), allowed: np.ndarray | None = None
    ) -> tuple[int, int] | None:
        """Nearest burning cell in the ordered sector; cells within `target_gap_cells` of an `avoid` cell (another
        engine's target, 4d) are skipped while other burning cells remain. `allowed` (D139): only these cells count
        (burning cells too hot for direct attack are left out)."""
        r0, r1, c0, c1 = sector_bounds(self.order_sector, ctx.n_cells)
        rows, cols = np.nonzero(ctx.fire.state[r0:r1, c0:c1] == BURNING)
        rows, cols = rows + r0, cols + c0
        if allowed is not None:
            keep = allowed[rows, cols]
            rows, cols = rows[keep], cols[keep]
        if rows.size == 0:
            return None
        r, c = cell_of(self.x, self.y, ctx.n_cells)
        if len(avoid):
            gap = self.cfg["target_gap_cells"]
            far = np.ones(rows.size, dtype=bool)
            for ar, ac in avoid:
                far &= np.maximum(np.abs(rows - ar), np.abs(cols - ac)) >= gap
            if far.any():
                rows, cols = rows[far], cols[far]
        i = int(np.argmin((rows - r) ** 2 + (cols - c) ** 2))
        return int(rows[i]), int(cols[i])

    def _standoff_cell(self, ctx: WorldContext, target: tuple[int, int]) -> tuple[int, int] | None:
        """Closest cell exactly `hose_reach` cells from the target that is outside the safety zone."""
        reach, safety = self.cfg["hose_reach_cells"], self.cfg["safety_radius_cells"]
        burning = np.argwhere(ctx.fire.state == BURNING)
        r, c = cell_of(self.x, self.y, ctx.n_cells)
        best, best_d = None, np.inf
        for dr in range(-reach, reach + 1):
            for dc in range(-reach, reach + 1):
                if max(abs(dr), abs(dc)) != reach:
                    continue  # only the ring at hose reach
                cr, cc = target[0] + dr, target[1] + dc
                if not (0 <= cr < ctx.fire.h and 0 <= cc < ctx.fire.w):
                    continue
                if np.max(np.abs(burning - (cr, cc)), axis=1).min() <= safety:
                    continue  # too close to some other burning cell
                d = (cr - r) ** 2 + (cc - c) ** 2
                if d < best_d:
                    best, best_d = (cr, cc), d
        return best

    def _work_attack(self, ctx: WorldContext, budget: float) -> float:
        target = self._attack_target(ctx)
        if target is None:
            arrived, _ = self._go(ctx, *sector_center_m(self.order_sector, ctx.n_cells), budget)
            self.status = UnitStatus.IDLE if arrived else UnitStatus.TRAVELING
            return 0.0
        r, c = cell_of(self.x, self.y, ctx.n_cells)
        reach = self.cfg["hose_reach_cells"]
        if max(abs(target[0] - r), abs(target[1] - c)) > reach or not on_map(self.x, self.y, ctx.n_cells):
            standoff = self._standoff_cell(ctx, target)
            if standoff is not None:
                self._go(ctx, *cell_center(*standoff), budget)
            self.status = UnitStatus.TRAVELING
            return 0.0
        self.status = UnitStatus.WORKING
        sprayed = 0
        litres = self.cfg["water_per_cell_L"]
        while sprayed < self.cfg["spray_cells_per_min"] and self.water_L >= litres:
            # D4: the hose delivers effective litres; a burning forest cell needs ~700 L to go out,
            # so the crew may spray the same cell for several minutes. Water is spent either way.
            ctx.fire.apply_water(*target, litres=litres * self.cfg["delivery_efficiency"], by=self.uid)
            x, y = cell_center(*target)
            ctx.events.append({"type": "spray", "x": x, "y": y, "liters": litres, "unit": self.uid})
            self.water_L -= litres
            ctx.water_used_L += litres
            sprayed += 1
            target = self._attack_target(ctx)
            if target is None or max(abs(target[0] - r), abs(target[1] - c)) > reach:
                break
        return 0.0

    # ------------------------------------------------------------ refill
    def _water_point(self, ctx: WorldContext) -> tuple[float, float]:
        return nearest_point(ctx.water_points_xy, self.x, self.y)

    def _work_refill(self, ctx: WorldContext, budget: float) -> float:
        if self.filling_left <= 0:
            arrived, budget = self._go(ctx, *self._water_point(ctx), budget)
            if not arrived:
                self.status = UnitStatus.TRAVELING
                return 0.0
            self.filling_left = self._fill_minutes()
        used = min(budget, self.filling_left)
        self.filling_left -= used
        self.status = UnitStatus.REFILLING
        if self.filling_left <= 1e-9:
            self.filling_left = 0.0
            self.water_L = self.capacity_L
            self.refilling = False
            self.refill_xy = None  # the next refill trip picks its water point again
            return budget - used
        return 0.0

    def _fill_minutes(self) -> float:
        """Hook-up + tank / pump rate (D100: 3 min + 3,000 L at 500 L/min = 9 min) 🔴."""
        return float(self.cfg["fill_hookup_min"] + self.capacity_L / self.cfg["fill_rate_L_per_min"])

    # ------------------------------------------------------------ main script
    def _safety_retreat(self, ctx: WorldContext, budget: float = 1.0) -> bool:
        """Safety first (§5.4): fire within 2 cells → move away until it is ≥ 5 cells away. True = retreated."""
        dist = self._fire_distance_cells(ctx)
        if dist <= self.cfg["safety_radius_cells"]:
            self.retreating = True
        if self.retreating:
            if dist >= self.cfg["retreat_clearance_cells"]:
                self.retreating = False
            else:
                self._go(ctx, *self._escape_point(ctx), budget, escaping=True)
                self.status = UnitStatus.TRAVELING
                return True
        return False

    def tick(self, ctx: WorldContext, dt_min: float = 1.0) -> None:
        if not self.available(ctx.t_min):
            self.status = UnitStatus.CAUGHT if self.injured else UnitStatus.IDLE
            return
        budget = dt_min
        if self._safety_retreat(ctx, budget):
            self.busy_min += dt_min
            return
        self._run_order(ctx, budget, dt_min)

    def _run_order(self, ctx: WorldContext, budget: float, dt_min: float) -> None:
        """Carry out the current order for the rest of the minute (a few job changes can happen inside it)."""
        mode = self.order_mode
        if mode == CrewMode.ATTACK and self.water_L < self.cfg["water_per_cell_L"]:
            self.refilling = True  # auto-refill when the tank is empty
        for _ in range(4):
            if budget <= 1e-9:
                break
            if self.refilling or mode == CrewMode.REFILL:
                if mode == CrewMode.REFILL and self.water_L >= self.capacity_L and self.filling_left <= 0:
                    self.status = UnitStatus.IDLE
                    break
                budget = self._work_refill(ctx, budget)
            elif mode == CrewMode.RETREAT:
                arrived, budget = self._go(ctx, *ctx.staging_xy, budget)
                self.status = UnitStatus.IDLE if arrived else UnitStatus.TRAVELING
                break
            elif mode == CrewMode.LINE:
                budget = self._work_line(ctx, budget)
            else:
                budget = self._work_attack(ctx, budget)
        if self.status != UnitStatus.IDLE:
            self.busy_min += dt_min

    def check_caught(self, ctx: WorldContext) -> bool:
        """After the fire moves: is the crew standing in a burning cell? (crew lost; C_crew in configs/reward.yaml)."""
        if self.injured or not on_map(self.x, self.y, ctx.n_cells) or not self.available(ctx.t_min):
            return False
        if ctx.fire.state[cell_of(self.x, self.y, ctx.n_cells)] == BURNING:
            self.injured = self.caught = True
            self.status = UnitStatus.CAUGHT
            ctx.events.append({"type": "caught", "x": self.x, "y": self.y, "unit": self.uid})
            return True
        return False
