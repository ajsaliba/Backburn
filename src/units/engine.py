"""Fire engine script: a truck with a tank that drives on roads only, and its crew who walk out to cut line
(SIM-V2 Phase 4d, D100, D103).

Orders (sector, mode), as the v1 crew (src/units/crew.py) but tied to the road network:
  ATTACK  — hose from the parked truck (Batch 1 Step 2 final, D136): the truck parks on a road cell outside its
            stand-off (D139); it sprays cells whose centre lies within `hose_reach_m` (120 m, straight line) of its road
            cell. The crew stands at the NOZZLE: the truck's own cell for a cell next to it, else a cell next to the
            sprayed one (not burning, passable, in the black or not due to burn within `retreat_arrival_min`). A new
            nozzle position costs `hose_setup_min` (walking the hose out included) before the first spray; the
            episode records the crew there (`crew`, reason `hose_setup` / `hose`: the hose runs truck → crew).
            Without a road layer the v1 rule stays (spray from the truck, `hose_reach_cells`).
  LINE    — the crew gets off at a park cell and WALKS (passable cells only, Tobler × land-cover walk factor) to
            the line along the sector edge that faces the fire, cuts it at the hand-line rate, and walks back to
            the truck when the next cell is beyond `max_walk_m` of it (the truck then moves to a closer park cell).
  REFILL  — drive to the nearest roadside water point and fill (hook-up + tank / pump rate, D100)
  RETREAT — the crew walks back, the truck drives to the staging point (a road cell) and waits
Any order other than LINE / ATTACK first brings the crew back to the truck.
Automatic: the safety rule of the v1 crews, with the Batch 1 fixes (D136). A crew on foot leaves a cell the fire can
reach within `retreat_arrival_min` by the LOCAL estimate from the fire physics (`WorldContext.local_arrival_min`; the
60 m threat map is too coarse next to a front); a hose crew in the black stays. It goes back to the truck only by a
safe way (through the black or away from the flames), else it walks clear on its own. A truck with its crew aboard
drives to the nearest road cell at least `retreat_clearance_cells` from the fire that it can still reach by an open
road; with no road open, the crew shelters in the black next to it. While the hose is out the crew regroups early if
the fire closes in on the truck. A crew that boarded gets off again the next minute at the earliest (one record path).
No stacking: an engine does not park within `park_gap_cells` of another engine's park cell, and two engines do not
pick targets within `target_gap_cells` of each other (`ctx.claims`).
Without a road layer (synthetic maps, a tile without a road cache) the engine drives like the v1 crew (terrain
router, src/units/pathing.py).

Engagement doctrine (Step 2b, D139), real firefighting rules on top of the above:
- Direct attack (a hose stream, or a crew one cell away) only on flames shorter than `direct_attack_max_flame_m` (the
  hauling chart). On hotter cells the crew wets ahead of the fire or cuts line instead.
- The truck's stand-off follows the flames: max(1 cell, 4 × the longest flame within 3 cells), the NWCG safety-zone
  rule, and it parks only where an open road still leads out. A slow flank can be worked from the next cell.
- At wind speeds of `roadside_only_wind_mps` or more the crew stays at the truck: no hose lay away from the road.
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
from src.units.anchored_line import plan_anchored_line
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


def _metres(a: tuple[int, int], b: tuple[int, int]) -> float:
    """Straight distance between two cell centres in metres."""
    return float(np.hypot(a[0] - b[0], a[1] - b[1])) * CELL_SIZE_M


class Engine(Crew):
    unit_type = UnitType.ENGINE

    @classmethod
    def create(
        cls, slot: int, index_of_type: int, units_cfg: dict, arrive_min: float, home_xy: tuple[float, float]
    ) -> Engine:
        """Engines and hand crews also need the road speed used off the map (`units.roads.offmap_speed_kmh`)."""
        section, offmap_kmh = units_cfg[cls.config_key], units_cfg["roads"]["offmap_speed_kmh"]
        return cls(slot, index_of_type, section, arrive_min, home_xy, offmap_kmh)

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
        self.walk_kind = "normal"  # how the current route was planned: normal | black | clear (D154)
        self.regrouping = False  # D154: called back to a threatened truck; ends when the crew is aboard
        self._held = False  # the last drive was stopped by the safety zone
        self.intercepting = False  # the ATTACK target came from interception (reason "intercept")
        self._wait_for: tuple[int, int] | None = None  # target this truck waits for (no road in reach)
        self.refill_xy: tuple[float, float] | None = None  # the water point of the current refill trip
        self.nozzle: tuple[int, int] | None = None  # ATTACK: the cell the crew sprays from (D136)
        self.setup_left = 0.0  # minutes of hose set-up left at the current nozzle
        self._hose_cell: tuple[int, int] | None = None  # the cell sprayed from `nozzle` (D187 hysteresis)
        self.setting_up = False  # this minute went into the hose set-up (reason hose_setup)
        self.boarded_this_minute = False  # a crew that boarded gets off again next minute at the earliest
        self.no_way_out = False  # the last escape search found no road cell clear of the fire (D139)
        self.left_truck = (
            False  # the crew left a truck with no road out and stays clear of it until a road opens (D139)
        )
        # Phase 5 progress rules (D214, configs/units.yaml `progress`): what this unit gave up on, and for how long.
        self._t = 0.0  # the current minute (set by tick)
        self._avoid: dict[tuple[int, int], float] = {}  # given-up target cells → minute until avoided
        self._bad_water: dict[
            tuple[float, float], float
        ] = {}  # water points no road reached → minute until avoided
        self._no_intercept_until = -1.0  # interception given up until this minute (re-target to the flames)
        self._staging_until = -1.0  # nothing reachable: back to staging until this minute
        self._wait_target: tuple[int, int] | None = None  # the interception cell the truck is waiting for
        self._wait_min = 0.0  # minutes of that wait
        self._route_fails = 0  # failed routes in a row
        self._still_min = 0.0  # minutes with a work order and no move, no work
        self._replans = 0  # re-plans since the unit last moved
        self._truck_left: float | None = (
            None  # minutes the truck had left after driving to its crew this minute
        )

    def set_order(self, sector: int, mode: int) -> None:
        super().set_order(sector, mode)
        if self.order_changed:
            self.park = self.target = self.refill_xy = self.nozzle = None
            # a new order gets a fresh start (the avoided cells and water points stay: they are about places)
            self._staging_until = self._no_intercept_until = -1.0
            self._still_min, self._replans, self._route_fails, self._wait_min = 0.0, 0, 0, 0.0

    # ------------------------------------------------------------ positions
    def start_minute(self) -> None:
        """A new physics minute: the truck's path and the crew's walk start where they stand."""
        super().start_minute()
        if not self.crew_on_foot:
            self.crew_x, self.crew_y = self.x, self.y  # aboard: the crew is where the truck is
        self.crew_trail = [(self.crew_x, self.crew_y)]
        self.boarded_this_minute = False
        self._truck_left = None

    def _may_get_off(self) -> bool:
        """The crew gets off only in a minute in which it has not boarded and the truck has not driven yet (D136), so
        the episode never shows a ride as a walk: its walk starts where the truck stood at the start of the minute."""
        return not self.boarded_this_minute and len(self.trail) == 1

    def _crew_mark(self) -> None:
        """Add the crew's current position to this minute's walk (skipped if it did not move)."""
        if not self.crew_trail or self.crew_trail[-1] != (self.crew_x, self.crew_y):
            self.crew_trail.append((self.crew_x, self.crew_y))

    def _on_hose(self) -> bool:
        """This order is hose work (a hand crew has none: its mode numbers mean other things)."""
        return self.order_mode == CrewMode.ATTACK

    def _keeps_crew_out(self) -> bool:
        """This order keeps the crew on foot; any other first brings it back to the truck."""
        return self.order_mode in (CrewMode.LINE, CrewMode.ATTACK) and not self.refilling

    def _reason(self) -> str:
        """Crew reasons + what only an engine does: held back by the fire, the crew on foot, interception."""
        reason = super()._reason()
        if reason in ("caught", "refill", "retreat"):
            return reason
        if self.crew_on_foot and self._on_hose() and self.nozzle is not None:
            return "hose_setup" if self.setting_up else "hose"  # the hose runs truck → crew (D136)
        if self._held:
            return "held_by_fire"
        if self.crew_on_foot and self.status == UnitStatus.TRAVELING:
            return "crew_walking"
        if self._on_hose() and self.status == UnitStatus.TRAVELING and self.intercepting:
            return "intercept"
        if self._t < self._staging_until and self._works():
            return "to_staging" if self.status == UnitStatus.TRAVELING else "staging"  # D214: nothing reachable
        return reason

    def report(self, t_min: float) -> dict:
        """Crew report; on ATTACK the aim is the target cell (interception or nearest flames)."""
        out = super().report(t_min)
        if out["reason"] != "turnout" and self._on_hose() and not self.refilling and self.target:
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

    # ------------------------------------------------------------ engagement doctrine (D139)
    def _standoff(self, ctx: WorldContext) -> np.ndarray:
        """Cells a truck must keep from any burning cell, per cell (depends on the flames around it)."""
        return ctx.standoff_cells(self.cfg["standoff"])

    def _truck_too_close(self, ctx: WorldContext) -> bool:
        """The truck stands inside its stand-off (never off the map)."""
        cell = self._truck_cell(ctx)
        return cell is not None and bool(ctx.fire_gap()[cell] < self._standoff(ctx)[cell])

    def _next_to_hot(self, ctx: WorldContext, cell: tuple[int, int]) -> bool:
        """A burning cell within one cell of `cell` has flames too long for this crew to work beside."""
        r, c = cell
        near = ctx.flame_length_m()[max(r - 1, 0) : r + 2, max(c - 1, 0) : c + 2]
        return bool(near.max() >= self.cfg["direct_attack_max_flame_m"])

    def _ember_zone(self, ctx: WorldContext, cell: tuple[int, int]) -> bool:
        """G4 (D151): in wind >= `ember_safety.wind_mps`, `cell` lies where embers from a burning cell can land: downwind of
        it, no farther than that cell's ember reach (`fire.spotting.max_cells`, `crown_max_cells` for a crown-fire cell)
        + `margin_cells`, and within `lateral_cells` of its downwind axis (≈ 3 × `fire.spotting.lateral_sigma_cells`).
        People on foot do not stand there: spot fires light up around them faster than they can walk out."""
        cfg = self.cfg.get("ember_safety")
        if not cfg or ctx.wind_speed_mps < float(cfg["wind_mps"]):
            return False
        spot = ctx.fire.cfg["spotting"]
        crown = ctx.fire.crown
        far = int(spot["crown_max_cells"] if crown.any() else spot["max_cells"]) + int(cfg["margin_cells"])
        r, c = cell
        r0, c0 = max(r - far, 0), max(c - far, 0)
        rows, cols = np.nonzero(ctx.fire.state[r0 : r + far + 1, c0 : c + far + 1] == BURNING)
        if rows.size == 0:
            return False
        rows, cols = rows + r0, cols + c0
        phi = np.radians(ctx.wind_from_deg)
        down_r, down_c = np.cos(phi), -np.sin(phi)  # row 0 is north; wind FROM phi blows towards (cos, -sin)
        dr, dc = r - rows, c - cols
        along = dr * down_r + dc * down_c
        lateral = np.abs(dr * down_c - dc * down_r)
        reach = np.where(crown[rows, cols], spot["crown_max_cells"], spot["max_cells"]) + int(
            cfg["margin_cells"]
        )
        return bool(((along > 0) & (along <= reach) & (lateral <= float(cfg["lateral_cells"]))).any())

    def _walk_back_min(self, at: tuple[float, float] | None = None) -> float:
        """G4: minutes the crew on foot needs to get back to its truck from where it stands (or from `at`): straight line
        at the flat walk speed × `ember_safety.walk_back_factor` for terrain and detours."""
        factor = float(self.cfg.get("ember_safety", {}).get("walk_back_factor", 1.0))
        x, y = (self.crew_x, self.crew_y) if at is None else at
        return float(np.hypot(x - self.x, y - self.y)) / self.walk * factor

    def _road_out(self, ctx: WorldContext) -> np.ndarray:
        """Road cells that still have an open way out by road (see `WorldContext.road_escape`)."""
        return ctx.road_escape(int(self.cfg["retreat_clearance_cells"]), self.cfg["retreat_arrival_min"])

    def _cut_off(self, ctx: WorldContext) -> bool:
        """The fire is near the truck and the road out is closing: leave while it can (D139). Near = closer than the
        retreat clearance; farther away the check is skipped, so the road search does not run every minute for nothing."""
        cell = self._truck_cell(ctx)
        if (
            cell is None
            or ctx.roads.speed[cell] <= 0
            or ctx.fire_gap()[cell] >= self.cfg["retreat_clearance_cells"]
        ):
            return False
        return not self._road_out(ctx)[cell]

    def _park_safe(self, ctx: WorldContext, cell: tuple[int, int]) -> bool:
        """A truck may stay parked on `cell`: the exact opposite of the rules that make it leave, so it never returns to a
        spot it must leave again the next minute (trucks did, until the fire reached them: bank_28, akkar_01)."""
        gap = ctx.fire_gap()[cell]
        if (
            gap < self._standoff(ctx)[cell]
            or self._foot_arrival_at(ctx, cell) <= self.cfg["retreat_arrival_min"]
        ):
            return False
        return gap >= self.cfg["retreat_clearance_cells"] or bool(self._road_out(ctx)[cell])

    def _stand_down_cells(self, ctx: WorldContext) -> int | None:
        """D153 strong-wind doctrine: in wind >= `strong_wind.wind_mps` no work on foot within `strong_wind.fire_cells`
        of the flames (LACES / stand-down in extreme wind; crews stay with their transport, roadside wet line only).
        Returns that distance in cells, or None when the rule is off or the wind is lighter."""
        cfg = self.cfg.get("strong_wind")
        if not cfg or ctx.wind_speed_mps < float(cfg["wind_mps"]):
            return None
        return int(cfg["fire_cells"])

    def _stood_down(self, ctx: WorldContext, cell: tuple[int, int]) -> bool:
        """D153: this cell is too close to the flames for people on foot in this wind."""
        k = self._stand_down_cells(ctx)
        return k is not None and int(ctx.fire_gap()[cell]) <= k

    def _clearance_cells(self, ctx: WorldContext) -> int:
        """How far from the fire a retreating truck goes: `retreat_clearance_cells`, and in strong wind (D153) out of the
        stand-down zone (before, it stopped at its edge and crept back a cell at a time as the fire came)."""
        k = self._stand_down_cells(ctx)
        base = int(self.cfg["retreat_clearance_cells"])
        return base if k is None else max(base, k + 1)

    def _roadside_only(self, ctx: WorldContext) -> bool:
        """Too windy to lay hose away from the road (spot fires can cut the crew off)."""
        return ctx.wind_speed_mps >= self.cfg["roadside_only_wind_mps"]

    # ------------------------------------------------------------ road driving
    def _park_near(
        self, ctx: WorldContext, target: tuple[int, int], reach: int, reach_m: float | None = None
    ) -> tuple[int, int] | None:
        """A reachable road cell within `reach` cells (Chebyshev) of `target`, outside the safety zone, not burning
        and not next to another engine's park cell; the one nearest to `target` (then to the truck) wins.
        `reach_m` (the hose, D136): also within this straight distance between cell centres.
        Only cells with an open way out by road (D139). Keeps the current park cell while it still qualifies."""
        roads, gap = ctx.roads, self.cfg["park_gap_cells"]
        fire_gap, standoff = ctx.fire_gap(), self._standoff(ctx)
        others = self._others(ctx, "park")

        def free(cell: tuple[int, int]) -> bool:
            return all(max(abs(cell[0] - o[0]), abs(cell[1] - o[1])) >= gap for o in others)

        def within(cell: tuple[int, int]) -> bool:
            return reach_m is None or _metres(cell, target) <= reach_m + 1e-6

        if (
            self.park is not None
            and max(abs(self.park[0] - target[0]), abs(self.park[1] - target[1])) <= reach
            and within(self.park)
            and self._park_safe(ctx, self.park)
            and free(self.park)
        ):
            return self.park
        r0, c0 = max(target[0] - reach, 0), max(target[1] - reach, 0)
        r1, c1 = target[0] + reach + 1, target[1] + reach + 1
        ok = (roads.component[r0:r1, c0:c1] == self._component(ctx)) & (
            fire_gap[r0:r1, c0:c1] >= standoff[r0:r1, c0:c1]
        )
        if ctx.arrival_min is not None:  # 4e: nor where the fire will be within retreat_arrival_min
            ok &= ctx.arrival_min[r0:r1, c0:c1] > self.cfg["retreat_arrival_min"]
        # D139: the same estimate that makes a parked truck leave, so it never picks a cell it must leave at once (with
        # the map alone a truck went back and forth every minute until the fire reached it, bank_28 2026-11-08).
        ok &= self._local_arrival(ctx)[r0:r1, c0:c1] > self.cfg["retreat_arrival_min"]
        if ok.any():  # D139: never park where the fire has closed every road out
            ok &= self._road_out(ctx)[r0:r1, c0:c1]
        rows, cols = np.nonzero(ok)
        if reach_m is not None:  # D136: the hose reaches a circle, not a square (no 127 m diagonals)
            keep = np.hypot(rows + r0 - target[0], cols + c0 - target[1]) * CELL_SIZE_M <= reach_m + 1e-6
            rows, cols = rows[keep], cols[keep]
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
        # Plan around the fire (not only the burning cells). Escaping, only burning cells are closed (the truck may start
        # inside the zone). D139: the close stand-off is for the work spot; a truck driving past keeps the wider zone.
        if escaping:
            blocked = ctx.fire.state == BURNING
        else:
            blocked = self._closed_roads(ctx, tx, ty)
        arrived, left = self.trip.drive(self, ctx.roads, blocked, tx, ty, budget)
        self._held = False
        if not escaping and self._truck_too_close(ctx):
            self.back_to(old, n_points)
            self.trip.reset()  # the stored route no longer starts here
            self._held = True  # held back by the safety zone: WAITING (4e)
            return False, 0.0
        return arrived and self.trip.reaches, left

    def _closed_roads(self, ctx: WorldContext, tx: float, ty: float) -> np.ndarray:
        """Cells a truck may not drive into on its way to (tx, ty): inside the stand-off everywhere, and inside the
        wider `safety_radius_cells` zone except on the last stretch to its goal (D139: a truck on a refill trip drove
        along the flames and was caught, chouf_01 2026-11-08; the close stand-off is only for parking at the work)."""
        gap, safety = ctx.fire_gap(), int(self.cfg["safety_radius_cells"])
        closed = (gap < self._standoff(ctx)) | (gap <= safety)
        if on_map(tx, ty, ctx.n_cells):
            r, c = cell_of(tx, ty, ctx.n_cells)
            r0, c0, reach = max(r - safety - 1, 0), max(c - safety - 1, 0), safety + 2
            closed[r0 : r + reach, c0 : c + reach] = (gap < self._standoff(ctx))[
                r0 : r + reach, c0 : c + reach
            ]
        return closed

    def _escape_point(
        self, ctx: WorldContext, x: float | None = None, y: float | None = None
    ) -> tuple[float, float]:
        """Truck: the road cell of its network piece at least retreat_clearance cells from the fire, nearest to it.
        With roads (D136): only cells it can still reach by an open road (burning cells closed), the soonest one; if
        none of them is clear of the fire, the reachable road cell farthest from the fire (drive away as far as the
        road allows; staying put was how a truck on a refill trip got caught); stay only with no road open at all.
        Crew on foot or no road layer: the v1 rule (safest clear direction)."""
        if ctx.roads is None or x is not None:
            return super()._escape_point(ctx, x, y)
        self.no_way_out = False
        ok = (ctx.roads.component == self._component(ctx)) & (ctx.fire_gap() >= self._clearance_cells(ctx))
        if ctx.arrival_min is not None:
            ok &= ctx.arrival_min > self.cfg["retreat_arrival_min"]
        # D139: and the finer local estimate (with the 60 m map alone, three trucks fled to one cell as it burned, akkar_01)
        ok &= self._local_arrival(ctx) > self.cfg["retreat_arrival_min"]
        truck = self._truck_cell(ctx)
        if truck is not None and ctx.roads.speed[truck] > 0:
            # D136: only cells the truck can still DRIVE to without entering a burning cell, the soonest one (the
            # straight-line nearest one may lie behind the fire on a cut road: trucks sat there until caught).
            minutes = ctx.roads.minutes_from([truck], ctx.fire.state == BURNING)
            reach = np.isfinite(minutes) & (ctx.roads.component == self._component(ctx))
            rows, cols = np.nonzero(ok & reach)
            if rows.size:
                i = int(np.argmin(minutes[rows, cols]))
                return cell_center(int(rows[i]), int(cols[i]))
            self.no_way_out = True  # D139: only partial escapes are left (see `_safety_retreat`)
            rows, cols = np.nonzero(reach)
            if rows.size == 0:
                return self.x, self.y
            gap = ctx.fire_gap()[rows, cols]
            far = gap == gap.max()  # farthest from the fire, then the soonest of those
            i = int(np.argmin(np.where(far, minutes[rows, cols], np.inf)))
            return cell_center(int(rows[i]), int(cols[i]))
        rows, cols = np.nonzero(ok)
        if rows.size == 0:
            return self.x, self.y
        r, c = cell_of(self.x, self.y, ctx.n_cells)
        i = int(np.argmin(np.hypot(rows - r, cols - c)))
        return cell_center(int(rows[i]), int(cols[i]))

    def _shelter_in_black(self, ctx: WorldContext) -> bool:
        """Trapped (no road out, D136): the crew gets out into an adjacent cell that cannot ignite (the black: BURNED /
        FIREBREAK / non-fuel, passable) and waits there — the black is the safety zone. True if it did."""
        if not on_map(self.x, self.y, ctx.n_cells) or ctx.walk_router is None:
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
    def _crew_into_black(self, ctx: WorldContext) -> bool:
        """A crew with no way back to its truck stays in, or steps into, an adjacent cell that cannot ignite (the black
        is the safety zone). Walking "as close as it can" took one along the flames, where it was caught (chouf_01,
        2026-11-08). True if it is in the black now."""
        if not on_map(self.crew_x, self.crew_y, ctx.n_cells):
            return False
        r, c = cell_of(self.crew_x, self.crew_y, ctx.n_cells)
        n, state, factor = ctx.n_cells, ctx.fire.state, ctx.walk_router.factor
        if int(state[r, c]) in BLACK:
            return True
        for dr in (0, -1, 1):
            for dc in (0, -1, 1):
                rr, cc = r + dr, c + dc
                if 0 <= rr < n and 0 <= cc < n and int(state[rr, cc]) in BLACK and factor[rr, cc] > 0:
                    self.crew_x, self.crew_y = cell_center(rr, cc)
                    self._crew_mark()
                    return True
        return False

    def _closed_cells(self, ctx: WorldContext, kind: str) -> np.ndarray:
        """Cells a walk of this kind may not use. normal: burning. black (D136): also unburned/wet cells due to burn
        within `retreat_arrival_min` (local estimate from the fire physics). clear (D154, the walk out to a line cell):
        also every cell within `safety_radius_cells` of the flames, where the crew would at once turn back."""
        burning = ctx.fire.state == BURNING
        if kind == "black":
            state = ctx.fire.state
            burnable = (state == UNBURNED) | (state == WET)
            return burning | (burnable & (self._local_arrival(ctx) <= self.cfg["retreat_arrival_min"]))
        if kind == "clear":
            k = max(
                int(self.cfg["safety_radius_cells"]), self._stand_down_cells(ctx) or 0
            )  # D153 in strong wind
            return burning | (ctx.fire_gap() <= k)
        return burning

    def _walk(
        self,
        ctx: WorldContext,
        tx: float,
        ty: float,
        budget: float,
        black_only: bool = False,
        clear: bool = False,
    ) -> tuple[bool, float]:
        """Walk the crew towards (tx, ty) over passable cells (walk router: land-cover walk factor × Tobler, never
        through burning cells). Returns (arrived, minutes left); a goal no walk reaches is never 'arrived'.
        `black_only` (D136): near the fire only through the black — unburned cells the fire can reach within
        `retreat_arrival_min` (local estimate) are closed too, and with no full safe route the crew does not walk "as
        close as it can" towards the flames. `clear` (D154): the route stays out of the safety radius (no full route:
        not 'arrived', and no waypoints, as for black_only)."""
        router = ctx.walk_router
        goal = router.cell_of(tx, ty)
        kind = "black" if black_only else "clear" if clear else "normal"
        # D154 (dithering fix): keep the planned route to the same goal; re-plan only when a cell left on it becomes closed
        # by the rule it was planned with (`_closed_cells` of its kind). Before, a normal route (no black way existed)
        # was dropped by the next black-only plan call, then re-planned, and the crew walked back and forth between the
        # two (bank_28, 2026-11-11).
        keep = goal == self.walk_goal
        if keep and self.walk_wps:
            still_closed = self._closed_cells(ctx, self.walk_kind)
            keep = not any(still_closed[router.cell_of(*w)] for w in self.walk_wps)
        if not keep:
            closed = self._closed_cells(ctx, kind)
            self.walk_wps, self.walk_reaches = router.route((self.crew_x, self.crew_y), (tx, ty), closed)
            self.walk_goal, self.walk_kind = goal, kind
            if kind != "normal" and not self.walk_reaches:
                self.walk_wps = []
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

    def _board(self, ctx: WorldContext, budget: float, escaping: bool = False) -> float:
        """The crew walks back to the truck and gets in. Returns the minutes left (0 while still walking).
        D214: boarding (stowing hose / tools) takes the rest of the minute (`progress.board_ends_minute`), so the
        recorded crew path of that minute is a walk only; escaping, the truck drives on with what both have left.
        If no walk reaches the truck (it stands on a bridge, the fire cut the way), the crew walks as close as it can
        and the truck drives to the road cell nearest to the crew; they board once within one cell of each other."""
        far = self._walk_back_min() > self.cfg["retreat_arrival_min"]
        if far and not self._truck_threatened(ctx):
            # D154: a walk back longer than the retreat margin is no safe escape route: the truck comes towards the crew
            # by road, when that is shorter (`_drive_to_crew`). Before, a crew 1 km from its truck walked back along the
            # fire's edge and was caught (bank_28 engine_4, minute 248).
            self._drive_to_crew(ctx, budget)
        self._walk(ctx, self.x, self.y, 0.0)  # plan only (no time spent)
        near = float(np.hypot(self.crew_x - self.x, self.crew_y - self.y)) <= 1.5 * CELL_SIZE_M
        if not near and not self.walk_reaches and self._crew_into_black(ctx):
            self.status = (
                UnitStatus.WAITING
            )  # D139: cut off from the truck: wait in the black until a way opens
            return 0.0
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
            self.crew_on_foot, self.walk_goal, self.regrouping = False, None, False
            self.crew_x, self.crew_y = self.x, self.y
            self.boarded_this_minute = (
                True  # D136: no "get off again" in the same minute (the record jumped 274 m)
            )
            self.nozzle, self.setup_left = None, 0.0  # the hose is back on the truck
            self._crew_mark()  # the walk of this minute ends at the truck (episode `crew`, on_foot false)
            if not escaping and self.cfg["progress"]["board_ends_minute"]:
                return 0.0
            # D214: the truck's own minute is spent too when it drove to its crew (it was counted twice: chouf_01
            # engine_4 min 125 drove 415 m out and back in one minute)
            return budget if self._truck_left is None else min(budget, self._truck_left)
        if (
            not near and not self.walk_wps and not self.walk_reaches
        ):  # stuck short of the truck: the truck comes to the crew
            self._drive_to_crew(ctx, budget)
        return 0.0

    def _drive_to_crew(self, ctx: WorldContext, budget: float) -> None:
        """The truck drives to the safe road cell nearest its crew, only if that brings it closer to them (D139): a
        "nearest safe cell" far away made the truck leave its crew, who were then caught on foot (chouf_01, bentael_01)."""
        if len(self.trail) > 1:
            return  # the truck already drove this minute
        truck = self._truck_cell(ctx)
        pick = self._park_near(ctx, cell_of(self.crew_x, self.crew_y, ctx.n_cells), 2 * ctx.n_cells)
        if pick is None or truck is None:
            return
        px, py = cell_center(*pick)
        crew_to_truck = float(np.hypot(self.x - self.crew_x, self.y - self.crew_y))
        if np.hypot(px - self.crew_x, py - self.crew_y) >= crew_to_truck:
            return
        # Closer in a straight line is not enough: the road there must be shorter than the crew's walk, or the truck loops
        # away along the network while its crew walks towards where it was.
        if ctx.roads.minutes_from([truck], ctx.fire.state == BURNING)[pick] < crew_to_truck / self.walk:
            self.park = pick
            _, self._truck_left = self._go(ctx, px, py, budget, escaping=True)

    def _regroup(self, ctx: WorldContext, budget: float) -> float:
        """The crew on foot goes back to the truck, by a safe way if there is one (D136: through the black or away from
        the flames, `_walk(black_only=True)`), else by the normal walk (never through burning cells). The truck never
        drives off without its crew: it waits, or comes to the crew if no walk reaches it (`_board`). (The WIP rule
        "crew walks away alone, truck drives clear" left crews 300–400 m from their truck in a 10 m/s wind fire,
        where they were caught: Akkar, 2026-11-08.)"""
        self._walk(ctx, self.x, self.y, 0.0, black_only=True)  # plan only (no time spent)
        near = float(np.hypot(self.crew_x - self.x, self.crew_y - self.y)) <= 1.5 * CELL_SIZE_M
        self.nozzle, self.setup_left = None, 0.0  # the hose is dropped
        if not (near or self.walk_wps):
            self.walk_goal = None  # no way through the black: plan the normal walk back
        if not near and self._truck_threatened(ctx):
            # D139: the truck does not sit waiting while the fire reaches it: it drives to the safe road cell nearest its
            # crew (it still never leaves without them; chouf_01 2026-11-08, a truck burned as its crew walked back).
            self._drive_to_crew(ctx, budget)
        return self._board(ctx, budget, escaping=True)

    def _crew_safety(self, ctx: WorldContext, budget: float) -> bool:
        """Safety rule for the crew on foot. True = it spent this minute moving away from the fire.
        D136: "soon" uses the local estimate from the fire physics; a hose crew works next to slow edges on purpose
        (only "soon" moves it), and in the black it stays (its cell cannot ignite)."""
        cx, cy = self.crew_x, self.crew_y
        hose = self._on_hose()
        on = on_map(cx, cy, ctx.n_cells)
        if self.left_truck:
            self._escape_point(
                ctx
            )  # is there a road out from the truck again, and is it safe to go back to it?
            if self.no_way_out or self._truck_threatened(ctx):
                # D139: it does not walk back to a truck the fire has cut off (one did, into the flames: akkar_01). It moves
                # only if the fire comes for it.
                near = (
                    on
                    and self._foot_arrival_at(ctx, cell_of(cx, cy, ctx.n_cells))
                    <= self.cfg["retreat_arrival_min"]
                )
                if near or self._fire_distance_cells(ctx, cx, cy) <= self.cfg["safety_radius_cells"]:
                    self._walk(ctx, *self._escape_point(ctx, cx, cy), budget)
                self.status = UnitStatus.TRAVELING
                return True
            self.left_truck = False
        if hose and not self.retreating and on and int(ctx.fire.state[cell_of(cx, cy, ctx.n_cells)]) in BLACK:
            return False
        dist = self._fire_distance_cells(ctx, cx, cy)
        # G4 (D151): "soon" = the fire (its head too: the arrival estimate covers the whole fire, not the nearest
        # burning cell) reaches the crew before it could walk back to the truck + the retreat margin; or embers can land
        # where it stands.
        here = cell_of(cx, cy, ctx.n_cells)
        at_truck = float(np.hypot(cx - self.x, cy - self.y)) <= 1.5 * CELL_SIZE_M
        soon = on and (
            self._foot_arrival_at(ctx, here) <= self.cfg["retreat_arrival_min"] + self._walk_back_min()
            or self._ember_zone(ctx, here)
            or (not at_truck and self._stood_down(ctx, here))  # D153: away from the transport near the fire
        )
        if soon or (dist <= self.cfg["safety_radius_cells"] and not hose):
            self.retreating = True
        if not self.retreating:
            return False
        self._escape_point(ctx)  # updates `no_way_out` for the truck, from where it stands
        truck_safe = not self._truck_too_close(ctx) and not (ctx.roads is not None and self.no_way_out)
        # D154: a retreat to a safe truck, once called, ends at the truck (LACES: escape route → safety zone); the truck's
        # own rule clears it after boarding. Before, "soon" (which includes the walk back) went false as the crew neared
        # its truck, it turned back to the hose or line, and "soon" came back: one-minute back and forth (bank_28).
        if not truck_safe and not soon and (hose or dist >= self.cfg["retreat_clearance_cells"]):
            self.retreating = False
            return False
        if truck_safe:
            left = self._regroup(ctx, budget)
            if not self.crew_on_foot and self._truck_threatened(
                ctx
            ):  # D139: aboard and threatened: drive out right away
                self.retreating = True
                self._go(ctx, *self._escape_point(ctx), left, escaping=True)
        elif at_truck and ctx.roads is not None and not self.no_way_out:
            # D136: the fire is at the truck but the crew is next to it: get in and drive out by road (a crew that
            # walked off on foot from its own truck was caught 5 cells away, Akkar 2026-11-08).
            left = self._board(ctx, budget, escaping=True)
            if not self.crew_on_foot:
                self.retreating = True
                self._go(ctx, *self._escape_point(ctx), left, escaping=True)
        else:
            # D154: the crew walks away from a truck the fire threatens or has cut off. It is now apart from it (the D139
            # `left_truck` rule): it does not walk back until the truck is safe again. Before, the retreat was released
            # a minute later and the order (refill: board) sent it back towards the burning truck (bank_28 engine_4).
            self.left_truck = True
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
        arrival = (
            self._arrival_at(ctx, self.x, self.y) if truck is None else self._foot_arrival_at(ctx, truck)
        )
        soon = arrival <= self.cfg["retreat_arrival_min"]
        # D153: in strong wind a transport with no roadside wet line to work (a hand crew, or an engine not on ATTACK or
        # with an empty tank) keeps its crew out of the stand-down zone too (val_bentael_01_23: a hand crew's transport
        # idled 4 cells from a 15 m/s fire until the roads closed, its crew left on foot and was caught).
        wet_line = self._on_hose() and self.water_L > 0
        if truck is not None and not wet_line and self._stood_down(ctx, truck):
            soon = True
        if self._truck_too_close(ctx) or soon or self._cut_off(ctx):
            self.retreating = True
        if not self.retreating:
            return False
        if dist >= self._clearance_cells(ctx) and not soon:
            self.retreating = False
            return False
        ex, ey = self._escape_point(ctx)
        at_road_end = self.no_way_out and float(np.hypot(ex - self.x, ey - self.y)) <= CELL_SIZE_M
        if at_road_end and (dist <= self.cfg["safety_radius_cells"] or soon):
            # D139: the fire has closed every road (spot fires cut akkar_01's trucks off on both sides): the crew shelters
            # in the black next to the truck, or leaves the truck and goes on foot. People come before the vehicle.
            if self._shelter_in_black(ctx):
                self.status = UnitStatus.WAITING
                return True
            if self._may_get_off():
                self.crew_on_foot, self.walk_goal, self.left_truck = True, None, True
                self.crew_x, self.crew_y = self.x, self.y
                self.crew_trail = [(self.x, self.y)]
                self._walk(ctx, *self._escape_point(ctx, self.x, self.y), budget)
            self.status = UnitStatus.TRAVELING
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

    def _local_arrival(self, ctx: WorldContext) -> np.ndarray:
        """The local fire-arrival estimate (minutes per cell, D136), in the box set by `local_arrival_margin_cells`."""
        return ctx.local_arrival_min(int(self.cfg["local_arrival_margin_cells"]))

    def _foot_arrival_at(self, ctx: WorldContext, cell: tuple[int, int]) -> float:
        """For people on foot and parked trucks (D136): the earlier of the arrival map and the local physics estimate,
        so a crew is not fooled by the 60 m threat map next to a fast front."""
        local = float(self._local_arrival(ctx)[cell])
        return local if ctx.arrival_min is None else min(local, float(ctx.arrival_min[cell]))

    def _too_late(self, ctx: WorldContext, cell: tuple[int, int]) -> bool:
        """Interception for LINE (4e): the fire reaches `cell` before the crew could walk there, cut it and get clear
        (straight walk at the flat speed + cut time at the fuel's rate + `retreat_arrival_min`), so skip it."""
        if ctx.arrival_min is None:
            return False
        x, y = cell_center(*cell)
        cx, cy = self.crew_xy()
        rate = self.line_rate(ctx.fuel_category[cell])
        need = np.hypot(x - cx, y - cy) / self.walk + CELL_SIZE_M / rate + self.cfg["retreat_arrival_min"]
        # D154: the same test the retreat rule uses once the crew stands there (local estimate + the walk back to the
        # truck), so a crew is not sent to a cell it would at once retreat from (bank_28: work → retreat every ~6 min).
        need += self._walk_back_min((x, y))
        return self._foot_arrival_at(ctx, cell) < need

    # ------------------------------------------------------------ LINE (crew on foot)
    def _plan_line(self, ctx: WorldContext) -> None:
        """G2 (D149): an anchored line that follows the fire's edge at a safe distance (src/units/anchored_line.py),
        when the config enables it and the arrival map exists; otherwise the v1 rule (the sector edge facing the fire)."""
        cfg = self.cfg.get("anchored_line")
        if not cfg or not cfg.get("enabled") or ctx.arrival_min is None:
            super()._plan_line(ctx)
            return
        speed = (
            float(cfg["travel_kmh"]) * 1000.0 / 60.0
        )  # m/min, straight line: ranks T only, the real trip is routed

        def eta(cell: tuple[int, int]) -> float:
            x, y = cell_center(*cell)
            return float(np.hypot(x - self.x, y - self.y)) / speed

        def rate(cell: tuple[int, int]) -> float:
            return self.line_rate(ctx.fuel_category[cell])

        box = sector_bounds(self.order_sector, ctx.n_cells)
        here = cell_of(self.x, self.y, ctx.n_cells)
        path = plan_anchored_line(ctx.fire.state, ctx.arrival_min, box, here, eta, rate, cfg)
        if path:
            self.line_cells = path
        else:  # the fire reaches no cell of the sector within max_min: the v1 edge
            super()._plan_line(ctx)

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
            or self._next_to_hot(ctx, self.line_cells[0])  # D139: too hot to work one cell from these flames
            or self._ember_zone(ctx, self.line_cells[0])  # G4 (D151): embers land there
            or self._stood_down(ctx, self.line_cells[0])  # D153: strong wind, too close to the flames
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
            if self.regrouping or self._truck_threatened(ctx):
                # D139: as on the hose: the crew comes back first, so the truck can still leave. D154: once called back
                # it goes all the way (before: the threat cleared a minute later and it turned back, bank_28 minute 154).
                self.regrouping = True
                self.status = UnitStatus.TRAVELING
                return self._regroup(ctx, budget)
            if not self._truck_within_walk(cell):
                self.status = UnitStatus.TRAVELING  # back to the truck, which then moves closer
                return self._board(ctx, budget)
            arrived, budget = self._walk(ctx, *cell_center(*cell), budget, clear=True)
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
        if free and ctx.roads.speed[truck] > 0 and self._truck_within_walk(cell) and self._may_get_off():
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
        rate = self.line_rate(ctx.fuel_category[row, col])
        self.cut_progress_m += rate * budget
        self.status = UnitStatus.WORKING
        if self.cut_progress_m >= CELL_SIZE_M:
            leftover = (self.cut_progress_m - CELL_SIZE_M) / rate
            self.cut_progress_m = 0.0
            if ctx.fire.make_firebreak(row, col):
                x, y = cell_center(row, col)
                ctx.events.append({"type": "firebreak", "x": x, "y": y, "unit": self.uid})
            if self.line_cells and self.line_cells[0] == cell:  # a LINE order (G3 roadside cuts have no list)
                self.line_cells.pop(0)
            return leftover
        return 0.0

    # ------------------------------------------------------------ ATTACK (hose from the parked truck, D136)
    def _drive_eta_min(self, x, y):
        """Rough minutes until the truck can spray at points (x, y): straight distance at an effective road speed
        (detours included, `intercept_drive_kmh` 🔴) + hose set-up time (`hose_setup_min` 🔴). Cheap on purpose: it only
        ranks candidate targets; the real drive is the road route."""
        speed = self.cfg["intercept_drive_kmh"] * 1000.0 / 60.0
        return np.hypot(x - self.x, y - self.y) / speed + self.cfg["hose_setup_min"]

    def _intercept_target(self, ctx: WorldContext) -> tuple[int, int] | None:
        """Interception (Phase 4e, D106): the unburned cell of the sector the fire reaches soonest but not before the
        truck can be there (arrival >= ETA), away from the other engines' targets. Kept while it still qualifies, so
        the engine does not hop between equal cells; re-checked every minute."""
        if ctx.arrival_min is None or ctx.t_min < self._no_intercept_until:
            return None  # D214: interception given up for now: work the flames instead
        r0, r1, c0, c1 = sector_bounds(self.order_sector, ctx.n_cells)
        t = self.target
        avoided = self._avoided(ctx)
        if (
            t is not None
            and t not in avoided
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
        for o in self._others(ctx, "target") + avoided:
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
        allowed = (
            ctx.flame_length_m() < self.cfg["direct_attack_max_flame_m"]
        )  # D139: no direct attack on hotter cells
        avoid = self._others(ctx, "target") + self._avoided(ctx)
        target = intercept or super()._attack_target(ctx, avoid=avoid, allowed=allowed)
        self.target = target
        self._claim(ctx, "target", target)
        return target

    # ------------------------------------------------------------ progress rules (Phase 5, D214)
    def _prog(self, key: str) -> float:
        """A number of the stuck-unit rules (configs/units.yaml `progress`)."""
        return float(self.cfg["progress"][key])

    def _avoided(self, ctx: WorldContext) -> list[tuple[int, int]]:
        """Target cells this unit gave up on and still avoids (expired ones are dropped)."""
        self._avoid = {c: t for c, t in self._avoid.items() if t > ctx.t_min}
        return list(self._avoid)

    def _give_up_target(self, ctx: WorldContext, intercept: bool) -> None:
        """Give up the current target (AUDIT_SPEED §G): avoid its cell for `give_up_min`; an interception also stops
        interception for that long, so the next minute re-targets the nearest flames it can work."""
        until = ctx.t_min + self._prog("give_up_min")
        if self.target is not None:
            self._avoid[self.target] = until
        if intercept:
            self._no_intercept_until = until
        self.target = self.park = self.nozzle = None
        self._wait_target, self._wait_min = None, 0.0
        self.trip.reset()

    def _route_failed(self, ctx: WorldContext) -> bool:
        """The last drive went nowhere: no road reaches the goal and the truck stands at the end of what it can reach."""
        return not self._held and not self.trip.reaches and not self.trip.cells and len(self.trail) == 1

    def _note_route_failure(self, ctx: WorldContext) -> None:
        """Count failed routes in a row; after `route_failures_to_staging` the unit goes back to staging."""
        self._route_fails += 1
        if self._route_fails >= self._prog("route_failures_to_staging"):
            self._to_staging(ctx)

    def _to_staging(self, ctx: WorldContext) -> None:
        """Nothing reachable to work: wait at staging for `give_up_min` (then the order is tried again)."""
        self._staging_until = ctx.t_min + self._prog("give_up_min")
        self._route_fails, self._replans = 0, 0
        self.park = self.target = self.nozzle = None
        self.line_cells = []
        self.trip.reset()

    def _check_intercept_wait(self, ctx: WorldContext, target: tuple[int, int], budget: float) -> None:
        """Interception wait rule: give up after `intercept_wait_max_min`, or at once when the fire is due at the target
        later than `intercept_eta_max_min` (val_bentael_01_11: 4 engines waited 5 h for a 0.7 m/min fire)."""
        if target != self._wait_target:
            self._wait_target, self._wait_min = target, 0.0
        self._wait_min += budget
        eta = float(ctx.arrival_min[target]) if ctx.arrival_min is not None else np.inf
        if self._wait_min >= self._prog("intercept_wait_max_min") or eta > self._prog(
            "intercept_eta_max_min"
        ):
            self._give_up_target(ctx, intercept=True)

    def _water_ok(self, ctx: WorldContext, xy: tuple[float, float]) -> bool:
        """A water point not given up on (no road reached it within the last `give_up_min`)."""
        return self._bad_water.get((float(xy[0]), float(xy[1])), -1.0) <= ctx.t_min

    def _work_refill(self, ctx: WorldContext, budget: float) -> float:
        """Crew refill rule + D214: a water point no road reaches is given up (the next one is tried); with every water
        point given up, the truck waits at staging instead of standing still on a dead-end road."""
        if ctx.roads is None or self.filling_left > 0:
            return super()._work_refill(ctx, budget)
        points = ctx.engine_water_points_xy
        if len(points) and not any(self._water_ok(ctx, p) for p in points):
            arrived, _ = self._go(ctx, *ctx.staging_xy, budget)
            self.status = UnitStatus.WAITING if arrived else UnitStatus.TRAVELING
            return 0.0
        left = super()._work_refill(ctx, budget)
        if self.status == UnitStatus.TRAVELING and self.refill_xy is not None and self._route_failed(ctx):
            self._bad_water[self.refill_xy] = ctx.t_min + self._prog("give_up_min")
            self.refill_xy, self.park = None, None
            self.trip.reset()
        return left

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

    def _hose_reach_cells(self) -> int:
        """The hose reach in whole cells (half-size of the search box; the circle `hose_reach_m` decides)."""
        return int(self.cfg["hose_reach_m"] // CELL_SIZE_M)

    def _safe_nozzle(self, ctx: WorldContext, cell: tuple[int, int]) -> bool:
        """A crew may stand on `cell` with the hose: in the black, or the fire not due there within
        `retreat_arrival_min` (local estimate): the same rule that makes it leave, so it never picks a cell it must
        leave at once. Next to a slow flank or the heel that holds; in front of a running head it does not.
        Never next to flames too long for direct attack (D139)."""
        if self._next_to_hot(ctx, cell):
            return False
        if int(ctx.fire.state[cell]) in BLACK:
            return True
        if self._ember_zone(ctx, cell):  # G4 (D151)
            return False
        return self._foot_arrival_at(ctx, cell) > self.cfg["retreat_arrival_min"]

    def _nozzle_for(
        self, ctx: WorldContext, truck: tuple[int, int], cell: tuple[int, int]
    ) -> tuple[int, int] | None:
        """Where the crew stands to spray `cell` (D136): the truck's own cell if `cell` is next to it, else a cell next
        to `cell` (the stream reaches one cell) that is not burning, passable on foot, safe (`_safe_nozzle`), not
        another engine's nozzle and within the hose reach of the truck: the current nozzle if it qualifies (no new
        set-up), else the one nearest the truck (the shortest hose)."""
        if max(abs(cell[0] - truck[0]), abs(cell[1] - truck[1])) <= 1:
            return None if self._next_to_hot(ctx, truck) else truck
        if self._roadside_only(ctx):  # D139: too windy to lay hose away from the truck
            return None
        n, state = ctx.n_cells, ctx.fire.state
        factor = None if ctx.walk_router is None else ctx.walk_router.factor
        others = set(self._others(ctx, "nozzle"))
        best, best_m = None, np.inf
        for dr in (-1, 0, 1):
            for dc in (-1, 0, 1):
                q = (cell[0] + dr, cell[1] + dc)
                if not (dr or dc) or not (0 <= q[0] < n and 0 <= q[1] < n):
                    continue
                if state[q] == BURNING or (factor is not None and factor[q] <= 0) or q in others:
                    continue
                metres = _metres(q, truck)
                if metres > self.cfg["hose_reach_m"] + 1e-6 or not self._safe_nozzle(ctx, q):
                    continue
                if q == self.nozzle:
                    return q
                if metres < best_m:
                    best, best_m = q, metres
        return best

    def _hose_pick(
        self, ctx: WorldContext, target: tuple[int, int]
    ) -> tuple[tuple[int, int] | None, tuple[int, int] | None]:
        """(cell to spray, nozzle), `_hose_choice` with hysteresis (D187): a choice that needs a NEW nozzle replaces
        the current cell + nozzle only if the current one no longer qualifies (`_hose_keep`) or the new cell is at
        least `nozzle_switch_margin_cells` nearer the attack target. Same nozzle = no new set-up: taken freely."""
        cell, nozzle = self._hose_choice(ctx, target)
        if nozzle == self.nozzle or not self._hose_keep(ctx):
            return cell, nozzle
        current = self._hose_cell
        margin_m = float(self.cfg["nozzle_switch_margin_cells"]) * CELL_SIZE_M
        if cell is not None and _metres(cell, target) + margin_m <= _metres(current, target):
            return cell, nozzle
        return current, self.nozzle

    def _hose_keep(self, ctx: WorldContext) -> bool:
        """The current cell + nozzle still qualify: the crew is on foot with a nozzle, the cell is still worth spraying
        (BURNING with flames short enough for direct attack, or UNBURNED to pre-wet), within hose reach of the truck,
        and `_nozzle_for` still gives the same nozzle (safe, passable, not claimed by another engine)."""
        cell, truck = self._hose_cell, self._truck_cell(ctx)
        if not self.crew_on_foot or self.nozzle is None or cell is None or truck is None:
            return False
        state = int(ctx.fire.state[cell])
        if state == BURNING:
            if ctx.flame_length_m()[cell] >= self.cfg["direct_attack_max_flame_m"]:
                return False
        elif state != UNBURNED:
            return False
        if _metres(cell, truck) > self.cfg["hose_reach_m"] + 1e-6:
            return False
        return self._nozzle_for(ctx, truck, cell) == self.nozzle

    def _hose_choice(
        self, ctx: WorldContext, target: tuple[int, int]
    ) -> tuple[tuple[int, int] | None, tuple[int, int] | None]:
        """(cell to spray, nozzle) from where the truck stands, or (None, None). Direct attack first: a burning cell
        of the sector whose centre is within `hose_reach_m` of the truck's road cell (a circle: 90 m straight or
        2 + 2 cells diagonal, not 3 + 1 or 3 + 3), those the current nozzle covers first (no new set-up), then the one
        nearest the target; else the target itself if it is UNBURNED and in reach (pre-wet it ahead of the front)."""
        truck = self._truck_cell(ctx)
        if truck is None or ctx.roads.speed[truck] <= 0:
            return None, None
        reach, reach_m = self._hose_reach_cells(), self.cfg["hose_reach_m"]
        r0, r1, c0, c1 = sector_bounds(self.order_sector, ctx.n_cells)
        lo_r, lo_c = max(truck[0] - reach, r0), max(truck[1] - reach, c0)
        hi_r, hi_c = min(truck[0] + reach + 1, r1), min(truck[1] + reach + 1, c1)
        if lo_r < hi_r and lo_c < hi_c:
            rows, cols = np.nonzero(ctx.fire.state[lo_r:hi_r, lo_c:hi_c] == BURNING)
            rows, cols = rows + lo_r, cols + lo_c
            ok = np.hypot(rows - truck[0], cols - truck[1]) * CELL_SIZE_M <= reach_m + 1e-6
            ok &= (
                ctx.flame_length_m()[rows, cols] < self.cfg["direct_attack_max_flame_m"]
            )  # D139: direct attack limit
            rows, cols = rows[ok], cols[ok]
            if self.nozzle is not None:
                covered = np.maximum(np.abs(rows - self.nozzle[0]), np.abs(cols - self.nozzle[1])) <= 1
            else:
                covered = np.zeros(rows.size, bool)
            for i in np.lexsort((np.hypot(rows - target[0], cols - target[1]), ~covered)):
                cell = (int(rows[i]), int(cols[i]))
                nozzle = self._nozzle_for(ctx, truck, cell)
                if nozzle is not None:
                    return cell, nozzle
        if ctx.fire.state[target] == UNBURNED and _metres(target, truck) <= reach_m + 1e-6:
            nozzle = self._nozzle_for(ctx, truck, target)
            if nozzle is not None:
                return target, nozzle
        if self._indirect_on() and self._direct_blocked(ctx, truck):  # G3: wet line instead of waiting
            for cell in self._wet_line_cells(ctx, truck):
                nozzle = self._nozzle_for(ctx, truck, cell)
                if nozzle is not None:
                    return cell, nozzle
        return None, None

    # ------------------------------------------------------------ G3 (D150): indirect work when direct attack is barred
    def _indirect_on(self) -> bool:
        return bool(self.cfg.get("indirect_work", {}).get("enabled", False))

    def _direct_blocked(self, ctx: WorldContext, truck: tuple[int, int]) -> bool:
        """Direct attack is not allowed from here: too windy to lay hose (`roadside_only_wind_mps`), or a burning cell
        within hose reach has flames at or above `direct_attack_max_flame_m` (D139)."""
        if self._roadside_only(ctx):
            return True
        reach = self._hose_reach_cells()
        r0, c0 = max(truck[0] - reach, 0), max(truck[1] - reach, 0)
        window = ctx.fire.state[r0 : truck[0] + reach + 1, c0 : truck[1] + reach + 1] == BURNING
        flames = ctx.flame_length_m()[r0 : truck[0] + reach + 1, c0 : truck[1] + reach + 1]
        return bool((window & (flames >= self.cfg["direct_attack_max_flame_m"])).any())

    def _wet_line_cells(self, ctx: WorldContext, truck: tuple[int, int]) -> list[tuple[int, int]]:
        """Unburned cells within hose reach that the fire reaches while a wetting would still be fully wet (arrival
        between the set-up + `retreat_arrival_min` and the full-wet time of the fire config), soonest first: a wet band
        along the road ahead of the fire."""
        if ctx.arrival_min is None:
            return []
        wet = ctx.fire.cfg["wet"]
        full_wet = float(wet["duration_min"]) * (1.0 - float(wet.get("fade_fraction", 0.0)))
        earliest = float(self.cfg["retreat_arrival_min"]) + float(self.cfg["hose_setup_min"])
        reach = self._hose_reach_cells()
        r0, c0 = max(truck[0] - reach, 0), max(truck[1] - reach, 0)
        r1, c1 = min(truck[0] + reach + 1, ctx.n_cells), min(truck[1] + reach + 1, ctx.n_cells)
        arrival = ctx.arrival_min[r0:r1, c0:c1]
        ok = (ctx.fire.state[r0:r1, c0:c1] == UNBURNED) & (arrival >= earliest) & (arrival <= full_wet)
        rows, cols = np.nonzero(ok)
        rows, cols = rows + r0, cols + c0
        near = np.hypot(rows - truck[0], cols - truck[1]) * CELL_SIZE_M <= self.cfg["hose_reach_m"] + 1e-6
        rows, cols = rows[near], cols[near]
        order = np.argsort(ctx.arrival_min[rows, cols], kind="stable")
        return [(int(rows[i]), int(cols[i])) for i in order]

    def _roadside_cut_cell(self, ctx: WorldContext, truck: tuple[int, int]) -> tuple[int, int] | None:
        """G3: when there is no water work, the crew cuts line on a cell beside the parked truck: the one the fire
        reaches soonest, but no sooner than the cut time + `indirect_work.margin_min` (it must be finished first)."""
        if ctx.arrival_min is None:
            return None
        margin = float(self.cfg["indirect_work"]["margin_min"])
        best, best_t = None, np.inf
        for dr in (-1, 0, 1):
            for dc in (-1, 0, 1):
                q = (truck[0] + dr, truck[1] + dc)
                if not (dr or dc) or not (0 <= q[0] < ctx.n_cells and 0 <= q[1] < ctx.n_cells):
                    continue
                if int(ctx.fire.state[q]) not in (UNBURNED, WET) or self._next_to_hot(ctx, q):
                    continue
                if self._stood_down(ctx, q):
                    continue  # D153: strong wind, no cutting on foot this close to the fire (wet line only)
                need = (CELL_SIZE_M - self.cut_progress_m) / self.line_rate(ctx.fuel_category[q]) + margin
                t = float(ctx.arrival_min[q])
                if need <= t < best_t:
                    best, best_t = q, t
        return best

    def _work_attack(self, ctx: WorldContext, budget: float) -> float:
        """ATTACK with roads (D136): pick the target (interception, else nearest flames), park within hose reach of
        it, the crew lays the hose out to the nozzle (`hose_setup_min` per new nozzle position) and sprays. A truck
        that shares its spot with another engine first moves; one that cannot get within reach WAITS. The truck does
        not drive off while the hose is out: the crew comes back first (normally, or early and by a safe way when the
        fire closes in on the truck)."""
        if ctx.roads is None:
            return super()._work_attack(ctx, budget)
        target = self._attack_target(ctx)
        cell, nozzle = (None, None)
        if target is not None and not self._crowded(ctx):
            cell, nozzle = self._hose_pick(ctx, target)
        if self.crew_on_foot:
            self.status = UnitStatus.TRAVELING
            if self.regrouping or self._truck_threatened(ctx):
                self.regrouping = True  # D154: once called back, the crew goes all the way to the truck
                return self._regroup(
                    ctx, budget
                )  # the fire is closing in on the truck: drop the hose, regroup now
            if cell is None:
                return self._board(ctx, budget)  # nothing in reach from here: hose back on the truck
            return self._hose_work(ctx, cell, nozzle, budget)
        if target is None:  # nothing in the sector yet: drive towards it and wait there
            arrived, _ = self._go(ctx, *sector_center_m(self.order_sector, ctx.n_cells), budget)
            self.status = UnitStatus.WAITING if arrived else UnitStatus.TRAVELING
            return 0.0
        if cell is None:
            park = self._standoff_cell(ctx, target)
            if park is None:
                self.status = UnitStatus.WAITING
                self._give_up_target(
                    ctx, intercept=self.intercepting
                )  # D214: no road near it: try another target
                self._note_route_failure(ctx)
                return 0.0
            arrived, left = self._go(ctx, *cell_center(*park), budget)
            if not arrived and self._route_failed(ctx):
                self.status = UnitStatus.WAITING  # D214: no road gets there: the next target, or staging
                self._give_up_target(ctx, intercept=self.intercepting)
                self._note_route_failure(ctx)
                return 0.0
            if arrived:
                self._route_fails = 0
            truck = self._truck_cell(ctx)
            if arrived and truck is not None and self._indirect_on() and self._direct_blocked(ctx, truck):
                cut = self._roadside_cut_cell(
                    ctx, truck
                )  # G3: no water work in reach: cut line beside the road
                if cut is not None:
                    return self._cut(ctx, cut, left)
            self.status = UnitStatus.WAITING if arrived or self._held else UnitStatus.TRAVELING
            if self.status == UnitStatus.WAITING and self.intercepting:
                self._check_intercept_wait(ctx, target, max(budget, 1e-3))
            return 0.0
        if not self._may_get_off():  # the ride and the walk of one minute are recorded apart (one crew path)
            self.status = UnitStatus.WAITING
            return 0.0
        self.crew_on_foot, self.walk_goal = True, None  # parked: the crew gets off with the hose
        self.crew_x, self.crew_y = self.x, self.y
        self.crew_trail = [(self.x, self.y)]
        self.nozzle = None  # a new nozzle position: set-up from the start
        return self._hose_work(ctx, cell, nozzle, budget)

    def _hose_work(
        self, ctx: WorldContext, cell: tuple[int, int], nozzle: tuple[int, int], budget: float
    ) -> float:
        """One minute on the hose: a new nozzle position starts `hose_setup_min` of set-up (walking the hose out to it
        by a safe way is part of it), then the crew sprays `cell` from there."""
        if nozzle != self.nozzle:
            self.nozzle, self.setup_left, self.walk_goal = nozzle, float(self.cfg["hose_setup_min"]), None
        self._hose_cell = cell
        self._claim(ctx, "nozzle", nozzle)
        self.status = UnitStatus.WORKING
        self.setting_up = True
        if cell_of(self.crew_x, self.crew_y, ctx.n_cells) != nozzle:
            nx, ny = (self.x, self.y) if nozzle == self._truck_cell(ctx) else cell_center(*nozzle)
            arrived, left = self._walk(ctx, nx, ny, budget, black_only=True)
            self.setup_left = max(self.setup_left - (budget - left), 0.0)
            if not arrived:
                if not self.walk_wps:  # no safe walk reaches it: drop this nozzle, try another next minute
                    self.nozzle, self.walk_goal = None, None
                return 0.0
            budget = left
        if self.setup_left > 1e-9:
            self.setup_left = max(self.setup_left - budget, 0.0)
            return 0.0  # spraying starts the minute after the set-up ends
        self.setting_up = False
        return self._spray(ctx, cell)

    def _truck_threatened(self, ctx: WorldContext) -> bool:
        """While the crew is out on the hose (D136): the fire is inside the truck's safety zone, or could reach the
        truck before the crew has walked back to it plus the retreat margin (local estimate). Then the crew comes back
        first, so the truck can still leave by road."""
        truck = self._truck_cell(ctx)
        if truck is None:
            return False
        if self._truck_too_close(ctx) or self._cut_off(ctx):
            return True
        walk_back = float(np.hypot(self.crew_x - self.x, self.crew_y - self.y)) / self.walk
        return self._foot_arrival_at(ctx, truck) <= self.cfg["retreat_arrival_min"] + walk_back

    def _spray(self, ctx: WorldContext, cell: tuple[int, int]) -> float:
        """One minute of spraying `cell` from the nozzle (the tank is in the truck: low water = refill trip)."""
        litres = self.cfg["water_per_cell_L"]
        if self.water_L < litres:
            self.refilling = True  # the crew walks back with the hose, then the truck refills
            return 0.0
        ctx.fire.apply_water(*cell, litres=litres * self.cfg["delivery_efficiency"], by=self.uid)
        x, y = cell_center(*cell)
        ctx.events.append({"type": "spray", "x": x, "y": y, "liters": litres, "unit": self.uid})
        self.water_L -= litres
        ctx.water_used_L += litres
        self.status = UnitStatus.WORKING
        return 0.0

    def _standoff_cell(self, ctx: WorldContext, target: tuple[int, int]) -> tuple[int, int] | None:
        """ATTACK: where to park (a road cell within hose reach); with roads off, the v1 standoff ring."""
        if ctx.roads is None:
            return super()._standoff_cell(ctx, target)
        self._claim(ctx, "park", None)  # its own old park cell does not block it
        if self._wait_for == target and self.park is not None and self._park_safe(ctx, self.park):
            # Already waiting for this target (no road within reach): keep the spot, no whole-window search per minute.
            self._claim(ctx, "park", self.park)
            return self.park
        reach = (
            1 if self._roadside_only(ctx) else self._hose_reach_cells()
        )  # D139: roadside work = next to the truck
        self.park = self._park_near(ctx, target, reach, reach_m=self.cfg["hose_reach_m"])
        self._wait_for = None
        if self.park is None:
            # No reachable road within hose reach: wait at the reachable road cell nearest to the target (D100).
            self.park = self._park_near(ctx, target, max(ctx.n_cells, 1))
            self._wait_for = target
        self._claim(ctx, "park", self.park)
        return self.park

    # ------------------------------------------------------------ REFILL
    def _water_point_safe(self, ctx: WorldContext, x: float, y: float) -> bool:
        """A water point away from the fire, off the map or not (D139: trucks drove to hydrants next to the flames)."""
        if not on_map(x, y, ctx.n_cells):
            return True
        cell = cell_of(x, y, ctx.n_cells)
        limit = self.cfg["retreat_arrival_min"]
        return (
            ctx.fire_gap()[cell] > self.cfg["safety_radius_cells"]
            and self._foot_arrival_at(ctx, cell) > limit
        )

    def _water_point(self, ctx: WorldContext) -> tuple[float, float]:
        """Roadside water points only (an engine fills from a hydrant / tank it can park at), on its own piece of the
        network, one truck per hydrant when there is a choice. Chosen once per refill trip (kept in `refill_xy`)."""
        if ctx.roads is None:
            return nearest_point(ctx.water_points_xy, self.x, self.y)
        if self.refill_xy is not None and self._water_point_safe(ctx, *self.refill_xy):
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
        safe = np.array([self._water_point_safe(ctx, *p) for p in points], bool)
        for ok in (
            reachable & ~taken & safe,
            reachable & safe,
            reachable & ~taken,
            reachable,
            np.ones(len(points), bool),
        ):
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
    def _station_alarm(self, ctx: WorldContext) -> None:
        """G4 (D151): a crew still at its station (alarm delay + turnout not over) sees a fire that comes within
        `station_alarm.cells` of it and leaves after `station_alarm.turnout_min`, while the roads are still open. Before,
        it sat out the whole delay and the fire closed every road first (val akkar_01_01, bentael_01_18: 6 crews lost
        at minutes 26–29 under every policy, do-nothing included)."""
        cfg = self.cfg.get("station_alarm")
        if not cfg or self.injured or not on_map(self.x, self.y, ctx.n_cells):
            return
        if int(ctx.fire_gap()[cell_of(self.x, self.y, ctx.n_cells)]) <= int(cfg["cells"]):
            self.arrive_min = min(self.arrive_min, ctx.t_min + float(cfg["turnout_min"]))

    def tick(self, ctx: WorldContext, dt_min: float = 1.0) -> None:
        self._t = ctx.t_min
        if not self.available(ctx.t_min):
            self._station_alarm(ctx)
        if ctx.roads is None or not self.available(ctx.t_min):
            super().tick(ctx, dt_min)
            return
        self._minute(ctx, dt_min)
        self._check_progress(ctx, dt_min)

    def _minute(self, ctx: WorldContext, dt_min: float) -> None:
        """One minute with roads: safety first (crew on foot, then the truck), then staging (D214), then the order."""
        ctx.claims[self.uid] = {}  # this minute's park / target / line cell, claimed below as they are used
        self._claim(ctx, "park", self._truck_cell(ctx))  # where the truck stands now (None off the map)
        budget = dt_min
        staging = ctx.t_min < self._staging_until and self._works()
        if self.crew_on_foot:
            if self._crew_safety(ctx, budget):
                self.busy_min += dt_min
                return
            if staging or not self._keeps_crew_out():
                budget = self._board(ctx, budget)
                if self.crew_on_foot:
                    self.status = UnitStatus.TRAVELING
                    self.busy_min += dt_min
                    return
        elif self._safety_retreat(ctx, budget):
            self.busy_min += dt_min
            return
        if staging:  # D214: nothing reachable to work: wait at staging, then try the order again
            arrived, _ = self._go(ctx, *ctx.staging_xy, budget)
            self.status = UnitStatus.WAITING if arrived else UnitStatus.TRAVELING
            return
        self._run_order(ctx, budget, dt_min)

    def _works(self) -> bool:
        """The order is work at the fire (LINE / ATTACK, or a refill trip), not a stand-by order."""
        return self.order_mode in (CrewMode.LINE, CrewMode.ATTACK) or self.refilling

    def _check_progress(self, ctx: WorldContext, dt_min: float) -> None:
        """Stuck rule (D214, AUDIT_SPEED §G): a unit with a work order that neither moves (truck or crew) nor works
        - next to the fire for `stuck_near_fire_min` → retreats (the safety rules then take it out by the black / road);
        - anywhere for `stuck_replan_min` → re-plans (its target, park, route and line are dropped and chosen again);
          a second time without moving → back to staging for `give_up_min`."""
        moved = len(self.trail) > 1 or len(self.crew_trail) > 1
        busy = self.status in (UnitStatus.WORKING, UnitStatus.REFILLING, UnitStatus.CAUGHT)
        if moved or busy or self.injured or not self._works() or ctx.t_min < self._staging_until:
            self._still_min = 0.0
            if moved:
                self._replans = 0
            return
        self._still_min += dt_min
        x, y = self.crew_xy()
        if (
            self._still_min >= self._prog("stuck_near_fire_min")
            and self._fire_distance_cells(ctx, x, y) <= self._prog("near_fire_cells")
            and not self.retreating
        ):
            self.retreating = True
            self._still_min = 0.0
            return
        if self._still_min >= self._prog("stuck_replan_min"):
            self._still_min = 0.0
            self._replans += 1
            if self._replans >= 2:
                self._to_staging(ctx)
                return
            if self.target is not None:
                self._avoid[self.target] = ctx.t_min + self._prog("give_up_min")
            if self.refill_xy is not None:
                self._bad_water[self.refill_xy] = ctx.t_min + self._prog("give_up_min")
            self.park = self.target = self.nozzle = self.refill_xy = None
            self.line_cells, self.walk_goal, self.walk_wps = [], None, []
            self._wait_target, self._wait_min = None, 0.0
            self.trip.reset()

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
        if (
            not self.crew_on_foot
            and self.boarded_this_minute
            and (self.crew_x, self.crew_y) != (self.x, self.y)
        ):
            # Boarded this minute and the truck drove on (D136, e.g. out of the fire): the crew rode the rest of the
            # minute, so its path ends where the truck is (on_foot false), not where it got in.
            self.crew_x, self.crew_y = self.x, self.y
            self._crew_mark()
        walked = [[round(px, 1), round(py, 1)] for px, py in self.crew_trail]
        if self.crew_on_foot or len(walked) > 1:  # on foot, or boarded this minute after a walk back
            end = walked[-1]
            frame["crew"] = {"x": end[0], "y": end[1], "on_foot": self.crew_on_foot, "path": walked}
        else:
            frame["crew"] = None  # aboard the whole minute: drawn at the truck
        return frame
