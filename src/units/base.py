"""Shared pieces of the unit scripts: the world context, movement and the Unit base class.

Units are scripts, not learners (PROJECT.md §5.4). The commander gives each unit a
(sector, mode) order; every physics minute the env calls `unit.tick(ctx)` and the script
reads the world and acts. Time is spent honestly: a unit has a 1-minute budget per tick and
travel, filling, refuelling, cutting and spraying all consume it.

Positions are metres from the window's top-left corner (x east, y south), the same as the
episode file. The window is W x W cells (contract v2: W = `scenario.window.cells`, read from the fire grid's
shape); off-map points (helibase, far dip site) simply have x/y outside 0..W·30 m.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
from scipy import ndimage

from src.contract import CELL_SIZE_M, UNIT_TYPE_NAMES, UnitStatus, UnitType
from src.fire.spread import FireGrid
from src.fire.terrain import bearing_to_vector
from src.units.grid import cell_index
from src.units.pathing import GroundRouter
from src.units.roadgraph import RoadGraph


@dataclass
class WorldContext:
    """Everything a unit script may read (and the fire grid it may change) during one tick."""

    fire: FireGrid
    elevation: np.ndarray
    tan_slope: np.ndarray
    upslope_deg: np.ndarray
    fuel_category: np.ndarray  # str array [H, W] ("grass", "shrub", "forest", "village", "")
    value: np.ndarray
    threat: np.ndarray  # 0–1, higher = fire arrives sooner (refreshed every decision)
    wind_speed_mps: float
    wind_from_deg: float
    hour: float  # local time of day, 0–24
    t_min: int  # minutes since episode start
    staging_xy: tuple[float, float]
    heli_base_xy: tuple[float, float]
    dip_sites_xy: np.ndarray  # [N, 2]
    water_points_xy: np.ndarray  # [N, 2]
    rng: np.random.Generator
    events: list[dict] = field(default_factory=list)
    water_used_L: float = 0.0
    # Truck routes over passable terrain (src/units/pathing.py). None = open flat ground everywhere,
    # crews then drive straight lines (used by the small unit tests).
    router: GroundRouter | None = None
    # Phase 4d (D100, D103): the road network the engines drive on (None = no road layer: v1 terrain driving), the
    # on-foot router of the engine crews (passable cells, walk factor × Tobler), the roadside water points the
    # engines fill at, and each engine's claimed park / target cell (kept by the env across minutes: no stacking).
    roads: RoadGraph | None = None
    walk_router: GroundRouter | None = None
    engine_water_points_xy: np.ndarray | None = None
    claims: dict = field(default_factory=dict)
    # Phase 4e: estimated minutes from now until the fire reaches each cell (inf = not within the threat horizon),
    # read back from the threat map of the last decision. Interception aims where the fire will be on arrival.
    arrival_min: np.ndarray | None = None
    _fire_gap: np.ndarray | None = None
    _local_arrival: np.ndarray | None = None
    _flame_length: np.ndarray | None = None
    _standoff: np.ndarray | None = None
    _road_escape: np.ndarray | None = None

    def flame_length_m(self) -> np.ndarray:
        """Flame length (m) of every burning cell, 0 elsewhere (D139), computed once per minute like `fire_gap`."""
        if self._flame_length is None:
            self._flame_length = self.fire.flame_length_m()
        return self._flame_length

    def standoff_cells(self, cfg: dict) -> np.ndarray:
        """How far from any burning cell a truck must stay, in cells, per cell (D139): max(`min_cells`,
        `flame_factor` × the longest flame within `flame_window_cells`, rounded up to whole cells). The factor 4 is the
        NWCG safety-zone rule (separation ≈ 4 × flame height). `cfg` = `units.crew.standoff`."""
        if self._standoff is None:
            window = int(cfg["flame_window_cells"])
            lowest = int(cfg["min_cells"])
            flames = self.flame_length_m()
            out = np.full(flames.shape, lowest, dtype=np.int32)
            rows, cols = np.nonzero(flames)
            if rows.size:  # only around the flames, the rest of the map keeps the minimum
                r0, r1 = max(int(rows.min()) - window, 0), int(rows.max()) + window + 1
                c0, c1 = max(int(cols.min()) - window, 0), int(cols.max()) + window + 1
                near = ndimage.maximum_filter(flames[r0:r1, c0:c1], size=2 * window + 1, mode="constant")
                cells = np.ceil(float(cfg["flame_factor"]) * near / CELL_SIZE_M)
                out[r0:r1, c0:c1] = np.maximum(lowest, cells).astype(np.int32)
            self._standoff = out
        return self._standoff

    def road_escape(self, clearance_cells: int, arrival_limit_min: float) -> np.ndarray:
        """True for road cells that still have an open way out by road (D139): from them a road cell clear of the fire
        (at least `clearance_cells` away, not due to burn within `arrival_limit_min`) can be reached without entering a
        burning cell or one due to burn within that time, so a truck leaves before the fire closes the road, not after.
        Computed at most once per minute, and only when a truck near the fire needs it."""
        if self._road_escape is None:
            closed = self.fire.state == 1  # CellState.BURNING
            if self.arrival_min is not None:
                closed = closed | (self.arrival_min <= arrival_limit_min)
            clear = (self.roads.speed > 0) & (self.fire_gap() >= clearance_cells) & ~closed
            pieces = self.roads.open_pieces(closed)
            has_clear = np.zeros(int(pieces.max()) + 1, dtype=bool)
            has_clear[pieces[clear]] = True
            self._road_escape = has_clear[pieces] & ~closed & (self.roads.speed > 0)
        return self._road_escape

    def fire_gap(self) -> np.ndarray:
        """Chebyshev distance (cells) of every cell to the nearest burning cell (large where nothing burns), computed
        once per minute (the units act before the fire moves, so it stays valid for the whole tick)."""
        if self._fire_gap is None:
            burning = self.fire.state == 1  # CellState.BURNING
            if burning.any():
                self._fire_gap = ndimage.distance_transform_cdt(~burning, metric="chessboard")
            else:
                self._fire_gap = np.full(burning.shape, 10**6, dtype=np.int32)
        return self._fire_gap

    def local_arrival_min(self, margin_cells: int) -> np.ndarray:
        """Minutes until the fire could reach each cell, from the fire physics around it (D136): straight distance to
        the nearest burning cell / the rate of spread INTO the cell in the direction from that burning cell
        (`FireGrid.ros`, the direction of the 16 nearest that bearing). Flanks and backing get their own slow rates,
        the head its fast one. Computed in the fire's box + `margin_cells` (config
        `units.crew.local_arrival_margin_cells`; inf outside: far from the
        fire). People on foot (and trucks) use it with the threat-based `arrival_min`, which is pooled to 60 m and too
        coarse next to a running front. Spotting is not predicted. Cached per minute like `fire_gap`."""
        if self._local_arrival is None:
            fire = self.fire
            out = np.full(fire.state.shape, np.inf)
            burning = fire.state == 1  # CellState.BURNING
            if burning.any():
                rows, cols = np.nonzero(burning)
                m = int(margin_cells)
                r0, r1 = max(rows.min() - m, 0), min(rows.max() + m + 1, fire.h)
                c0, c1 = max(cols.min() - m, 0), min(cols.max() + m + 1, fire.w)
                box = burning[r0:r1, c0:c1]
                dist, (ir, ic) = ndimage.distance_transform_edt(~box, return_indices=True)
                gr, gc = np.indices(box.shape)
                # direction k whose offset points most along source → cell (cosine), per cell, from a lookup table
                reach = max(fire.h, fire.w)
                table = fire.direction_table(reach)
                k = table[(gr - ir) + reach, (gc - ic) + reach]
                ros = np.take_along_axis(fire.ros[:, r0:r1, c0:c1], k[None], axis=0)[0]
                with np.errstate(divide="ignore"):
                    est = np.where(ros > 0, dist * CELL_SIZE_M / np.maximum(ros, 1e-9), np.inf)
                # Cells a front is already pushing into: the exact time left at today's rates, from the accumulated
                # progress of each incoming front ((1 − progress_k) · d_k / ROS_k), which the distance estimate misses.
                edge = fire.edge_progress[:, r0:r1, c0:c1]
                ros_k = fire.ros[:, r0:r1, c0:c1]
                pushed = (edge > 0) & (ros_k > 0)
                if pushed.any():
                    left = np.where(
                        pushed, (1.0 - edge) * fire.dist_m[:, None, None] / np.maximum(ros_k, 1e-9), np.inf
                    )
                    est = np.minimum(est, left.min(axis=0))
                out[r0:r1, c0:c1] = est
                out[r0:r1, c0:c1][box] = 0.0
            self._local_arrival = out
        return self._local_arrival

    @property
    def n_cells(self) -> int:
        """Side of the physics window in cells (W)."""
        return self.fire.state.shape[0]


def cell_of(x: float, y: float, n_cells: int) -> tuple[int, int]:
    """(row, col) of the cell containing (x, y), clipped to an n_cells x n_cells window."""
    return cell_index(y, n_cells), cell_index(x, n_cells)


def cell_center(row: int, col: int) -> tuple[float, float]:
    return (col + 0.5) * CELL_SIZE_M, (row + 0.5) * CELL_SIZE_M


def on_map(x: float, y: float, n_cells: int) -> bool:
    """True if (x, y) lies inside the n_cells x n_cells window."""
    size = n_cells * CELL_SIZE_M
    return 0.0 <= x < size and 0.0 <= y < size


def tobler_factor(ctx: WorldContext, x: float, y: float, heading_deg: float) -> float:
    """Walking/driving speed factor from Tobler's hiking function, normalised to 1 on flat ground.

    v ∝ exp(−3.5·|s + 0.05|) where s = signed slope along the direction of travel (Tobler 1993).
    Uphill and steep downhill are both slower.
    """
    if not on_map(x, y, ctx.n_cells):
        return 1.0
    row, col = cell_of(x, y, ctx.n_cells)
    slope_along = ctx.tan_slope[row, col] * np.cos(np.radians(heading_deg - ctx.upslope_deg[row, col]))
    return float(np.exp(-3.5 * abs(slope_along + 0.05)) / np.exp(-3.5 * 0.05))


class Unit:
    """Common state of every unit slot, and the questions the rest of the system may ask ANY unit (D163).

    The env, the observation, the recorder and the evaluation never test which class a unit is. They ask the unit:
    `allowed_modes`, `check_caught`, `revealed`, `airborne_min`, `fuel_left_min`, `disabled`, and read the class facts
    below. A new unit type answers these in its own file and is added to `src/units/registry.py`; nothing else changes.
    """

    unit_type: UnitType = UnitType.HELI
    n_modes: int = 3
    config_key: str = ""  # section of configs/units.yaml with this type's numbers
    home: str = "station"  # logistics point where it waits before dispatch: "station" or "heli_base"
    ground_crew: bool = (
        False  # people on the ground: they see the cells around them and count in info["crew_min"]
    )
    fights_fire: bool = True  # False for scouts: their WORKING status is not "work on the fire" (evaluation)

    @classmethod
    def create(
        cls, slot: int, index_of_type: int, units_cfg: dict, arrive_min: float, home_xy: tuple[float, float]
    ) -> Unit:
        """Build one unit from the whole `units` config: each type picks its own section (and extras) here."""
        return cls(slot, index_of_type, units_cfg[cls.config_key], arrive_min, home_xy)

    def __init__(self, slot: int, index_of_type: int, cfg: dict, arrive_min: float, x: float, y: float):
        self.slot = slot
        self.uid = f"{UNIT_TYPE_NAMES[self.unit_type]}_{index_of_type}"
        self.cfg = cfg
        self.arrive_min = arrive_min  # dispatch delay: unit is not available before this
        self.x, self.y = x, y
        # What the unit moved along in the current physics minute (episode format v2 `path`, Phase 4g): the start
        # point, then every point it reached (road cell centres, waypoints, the drop target...). The env starts it
        # each minute (`start_minute`); every move calls `mark`; the viewer draws exactly this polyline (D98).
        self.trail: list[tuple[float, float]] = [(x, y)]
        self.reason = ""  # short code of what the script is doing now (episode `reason`, decision log)
        self.aim: tuple[float, float] | None = (
            None  # the point it is heading for / working at (episode `target`)
        )
        self.status = UnitStatus.IDLE
        self.order_sector = 0
        self.order_mode = self.default_mode()
        self.order_changed = True
        self.injured = False
        self.water_L = 0.0
        self.capacity_L = 0.0
        self.busy_min = 0.0  # minutes spent not idle (crew_min / flight bookkeeping)
        self.airborne_min = 0.0  # minutes in the air (reward cost c_fly); stays 0 for ground units
        self.revealed: np.ndarray | None = (
            None  # cells seen from the air this minute (drones); None = sees nothing
        )
        self.direct_min = 0.0  # minutes of water on burning cells (D139, reporting only)
        self.indirect_min = 0.0  # minutes of water ahead of the fire or cutting line (D139, reporting only)

    # ------------------------------------------------------------ orders
    def default_mode(self) -> int:
        """The 'stand down' mode used before the first order."""
        raise NotImplementedError

    def set_order(self, sector: int, mode: int) -> None:
        """New order from the commander. Repeating the same order means 'keep doing it' (Phase 4e: orders persist).

        `order_changed` is True only for the call that changed the order. Before 4e it stayed True for ever after the
        first change, so every later decision re-planned the job (a repeated LINE started over each time)."""
        self.order_changed = (int(sector), int(mode)) != (self.order_sector, self.order_mode)
        self.order_sector, self.order_mode = int(sector), int(mode)

    def available(self, t_min: float) -> bool:
        return t_min >= self.arrive_min and not self.injured

    # ------------------------------------------------------------ capabilities (asked by the env, never by class)
    @property
    def disabled(self) -> bool:
        """True for a unit switched off in the config: masked to its stand-down mode, not drawn in the observation."""
        return False

    def stand_down_only(self, night: bool) -> bool:
        """True when the only order this unit can take now is its stand-down mode (PROJECT.md §5.6 masks)."""
        return self.disabled

    def allowed_modes(self, night: bool) -> np.ndarray:
        """Action mask over this unit's modes: all allowed, or only the stand-down mode (`stand_down_only`)."""
        if not self.stand_down_only(night):
            return np.ones(self.n_modes, dtype=bool)
        mask = np.zeros(self.n_modes, dtype=bool)
        mask[self.default_mode()] = True
        return mask

    def check_caught(self, ctx: WorldContext) -> bool:
        """After the fire moves: was this unit caught by the fire this minute? Only people on the ground can be."""
        return False

    def fuel_left_min(self) -> float | None:
        """Minutes of fuel or battery left (episode file `fuel`); None for units that do not track it."""
        return None

    # ------------------------------------------------------------ movement
    def start_minute(self) -> None:
        """A new physics minute: the path starts where the unit stands."""
        self.trail = [(self.x, self.y)]

    def mark(self) -> None:
        """Add the current position to this minute's path (skipped if the unit did not move)."""
        last = self.trail[-1]
        if abs(last[0] - self.x) > 1e-6 or abs(last[1] - self.y) > 1e-6:
            self.trail.append((self.x, self.y))

    def back_to(self, old: tuple[float, float], n_points: int) -> None:
        """Undo a move (the safety zone held the unit back): position `old`, path cut back to its first `n_points`."""
        self.x, self.y = old
        del self.trail[n_points:]

    def path(self) -> list[list[float]]:
        """This minute's path for the episode file, rounded like x / y; always ends at the unit's position."""
        self.mark()
        return [[round(px, 1), round(py, 1)] for px, py in self.trail]

    def move_towards(self, tx: float, ty: float, speed_m_min: float, budget_min: float) -> tuple[bool, float]:
        """Straight-line move. Returns (arrived, minutes left in the budget)."""
        dist = float(np.hypot(tx - self.x, ty - self.y))
        if dist <= 1e-6:
            return True, budget_min
        reach = speed_m_min * budget_min
        if reach >= dist:
            self.x, self.y = tx, ty
            self.mark()
            return True, budget_min - dist / speed_m_min
        self.x += (tx - self.x) / dist * reach
        self.y += (ty - self.y) / dist * reach
        self.mark()
        return False, 0.0

    def heading_to(self, tx: float, ty: float) -> float:
        """Compass bearing from the unit to (tx, ty)."""
        return float(np.degrees(np.arctan2(tx - self.x, -(ty - self.y))) % 360.0)

    # ------------------------------------------------------------ reporting
    def water_fraction(self) -> float:
        return self.water_L / self.capacity_L if self.capacity_L > 0 else 0.0

    def fuel_fraction(self) -> float:
        """Fuel (helicopter) or battery (drone) fraction; crews report 1."""
        return 1.0

    def to_frame(self, mode_names: list[str]) -> dict:
        """Unit entry of an episode frame (PROJECT.md §10.2)."""
        return {
            "id": self.uid,
            "type": UNIT_TYPE_NAMES[self.unit_type],
            "x": round(self.x, 1),
            "y": round(self.y, 1),
            "status": self.status.name.lower(),
            "water": round(self.water_L, 1),
            "order": [self.order_sector, mode_names[self.order_mode]],
        }

    def report(self, t_min: float) -> dict:
        """What the script is doing, for the episode file and the decision log (format v2, Phase 4g): a short reason
        code ("turnout" before the unit is dispatched, else the status name unless the type says more), the point it
        aims at, and its ETA there in minutes (None when the type has no simple ETA). Read from the unit's state;
        nothing is decided here."""
        if t_min < self.arrive_min:
            return {"reason": "turnout", "target": None, "eta_min": None}
        aim = None if self.aim is None else [round(self.aim[0], 1), round(self.aim[1], 1)]
        return {"reason": self.reason or self.status.name.lower(), "target": aim, "eta_min": None}

    def tick(self, ctx: WorldContext, dt_min: float = 1.0) -> None:
        raise NotImplementedError


def nearest_point(points: np.ndarray, x: float, y: float) -> tuple[float, float]:
    """The point in `points` [N, 2] closest to (x, y)."""
    d = np.hypot(points[:, 0] - x, points[:, 1] - y)
    i = int(np.argmin(d))
    return float(points[i, 0]), float(points[i, 1])


def offset_point(x: float, y: float, bearing_deg: float, dist_m: float) -> tuple[float, float]:
    """Point `dist_m` from (x, y) along a compass bearing (y grows south)."""
    east, north = bearing_to_vector(bearing_deg)
    return float(x + east * dist_m), float(y - north * dist_m)
