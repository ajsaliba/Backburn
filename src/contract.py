"""Contract v1 — the shared constants both teammates build against (PROJECT.md §5 + §10).

FROZEN on 2026-10-13. Mirrored line-for-line in `web/src/contract.ts`.
Changing anything here = PR touching both files + PROJECT.md §16 row + CONTRACT_VERSION + 1
(see the `/contract-change` skill). Tunable *numbers* (speeds, ROS parameters...) are NOT
here; they live in `configs/*.yaml`.
"""

from __future__ import annotations

from enum import IntEnum

CONTRACT_VERSION = 1

# ---------------------------------------------------------------- space & time (§5.1)
CELL_SIZE_M = 30.0  # one cell = 30 m x 30 m
MAP_CELLS = 128  # observation window = 128 x 128 cells, centred on the fire
SECTOR_CELLS = 16  # one command sector = 16 x 16 cells = 480 m x 480 m
SECTORS_PER_SIDE = MAP_CELLS // SECTOR_CELLS  # 8
N_SECTORS = SECTORS_PER_SIDE * SECTORS_PER_SIDE  # 64
PHYSICS_STEP_MIN = 1  # fire spreads and units move once per sim-minute
DECISION_EVERY_MIN = 5  # the commander acts every 5 sim-minutes
EPISODE_MAX_DECISIONS = 72  # 72 x 5 min = 6 h ("initial attack")
EPISODE_MAX_MIN = EPISODE_MAX_DECISIONS * DECISION_EVERY_MIN
CELL_AREA_HA = CELL_SIZE_M * CELL_SIZE_M / 10_000.0  # 0.09 ha


# ---------------------------------------------------------------- cell states (§5.2)
class CellState(IntEnum):
    """Dynamic state of one cell. Stored as uint8 in FireGrid.state."""

    UNBURNED = 0  # can ignite
    BURNING = 1  # spreads to neighbours; burns for a fuel-dependent time
    BURNED = 2  # no fuel left
    WET = 3  # water dropped; cannot ignite for k minutes, then UNBURNED
    FIREBREAK = 4  # fuel removed by a crew; cannot ignite (spotting can jump it)
    NONFUEL = 5  # never burns


CELL_STATE_NAMES = [s.name for s in CellState]  # names used in the episode file


# ---------------------------------------------------------------- observation (§5.5)
class Channel(IntEnum):
    """Channel order of the observation grid float32[14, 128, 128]."""

    BURNING = 0
    BURNED = 1
    WET = 2  # remaining wet time, 0-1
    FIREBREAK = 3
    NONFUEL = 4
    SPREAD_POTENTIAL = 5  # ROS now, normalised
    ELEVATION = 6  # normalised
    SLOPE = 7
    VALUE = 8  # log-scaled value map
    THREAT = 9  # est. time until fire arrives, 0-1, higher = sooner
    HELI_POS = 10
    CREW_POS = 11
    DRONE_POS = 12
    SEEN = 13  # all 1s in v1; drone-revealed cells in v2


N_CHANNELS = len(Channel)  # 14

# Status vector: global part, then one block per unit slot.
VEC_GLOBAL_FIELDS = [
    "time_sin", "time_cos", "night", "min_to_dark",
    "wind_speed", "wind_dir_sin", "wind_dir_cos",
    "forecast_wind_speed", "forecast_dir_sin", "forecast_dir_cos",
    "moisture_very_dry", "moisture_dry", "moisture_moderate",
]  # fmt: skip
VEC_UNIT_FIELDS = [
    "available", "x", "y",
    "status_idle", "status_traveling", "status_working", "status_refilling", "status_grounded",
    "water", "fuel_or_battery", "sector", "mode",
]  # fmt: skip


def vec_size(n_slots: int) -> int:
    """Length of the status vector for a fleet with `n_slots` unit slots."""
    return len(VEC_GLOBAL_FIELDS) + n_slots * len(VEC_UNIT_FIELDS)


MOISTURE_SCENARIOS = ["very_dry", "dry", "moderate"]  # one-hot order in the vector


# ---------------------------------------------------------------- units & actions (§5.4, §5.6)
class UnitType(IntEnum):
    HELI = 0
    CREW = 1
    DRONE = 2


UNIT_TYPE_NAMES = ["heli", "crew", "drone"]  # names used in the episode file


class HeliMode(IntEnum):
    DROP = 0
    REFILL = 1
    HOLD = 2


class CrewMode(IntEnum):
    LINE = 0
    ATTACK = 1
    REFILL = 2
    RETREAT = 3


class DroneMode(IntEnum):
    SCAN = 0
    HOLD = 1
    RETURN = 2


MODES: dict[UnitType, type[IntEnum]] = {
    UnitType.HELI: HeliMode,
    UnitType.CREW: CrewMode,
    UnitType.DRONE: DroneMode,
}


class UnitStatus(IntEnum):
    """Status one-hot order in the vector; lowercase names go in the episode file."""

    IDLE = 0
    TRAVELING = 1
    WORKING = 2
    REFILLING = 3
    GROUNDED = 4


UNIT_STATUS_NAMES = [s.name.lower() for s in UnitStatus]

# v1 fleet: 2 helicopters, 2 crews, 2 drones (fixed slot order).
V1_FLEET = [UnitType.HELI, UnitType.HELI, UnitType.CREW, UnitType.CREW, UnitType.DRONE, UnitType.DRONE]


def action_nvec(fleet: list[UnitType]) -> list[int]:
    """MultiDiscrete sizes: for every slot, (sector 0-63, mode)."""
    nvec: list[int] = []
    for unit_type in fleet:
        nvec += [N_SECTORS, len(MODES[unit_type])]
    return nvec


ACTION_NVEC_V1 = action_nvec(V1_FLEET)  # [64,3, 64,3, 64,4, 64,4, 64,3, 64,3]

# ---------------------------------------------------------------- reward (§5.6)
# Terms are contract; their weights below are the v1 defaults (configs/reward.yaml may
# override them for sensitivity analysis, but not add or remove terms).
REWARD_TERMS = ["value_lost", "heli_flight_min", "crew_caught", "fire_out_bonus"]
GAMMA = 0.99

# Value weights per protected class (§5.2, 🔴 draft — tune via configs/tiles.yaml).
VALUE_CLASSES = ["village", "cedar", "farm", "forest", "shrub", "grass"]
VALUE_WEIGHTS_V1 = {"village": 100.0, "cedar": 50.0, "farm": 20.0, "forest": 1.0, "shrub": 0.5, "grass": 0.3}

# `info` keys returned by env.step (§5.6)
INFO_KEYS = ["burned_ha", "value_lost", "water_used_L", "flight_min", "crew_min", "fire_out", "units"]

# ---------------------------------------------------------------- episode file (§10.2)
EPISODE_TOP_KEYS = ["contract_version", "header", "frames"]
EPISODE_HEADER_KEYS = ["map_id", "policy", "seed", "config", "start_hour"]
EPISODE_FRAME_KEYS = ["t", "fire", "units", "events", "wind", "metrics"]
EVENT_TYPES = ["drop", "spray", "firebreak", "spot", "ignite", "caught", "wind_shift"]


def cell_index(row: int, col: int) -> int:
    """Flat cell index used in the episode file: row * 128 + col."""
    return row * MAP_CELLS + col


def sector_of_cell(row: int, col: int) -> int:
    """Sector id (0-63, row-major) that contains a cell."""
    return (row // SECTOR_CELLS) * SECTORS_PER_SIDE + (col // SECTOR_CELLS)


def sector_bounds(sector: int) -> tuple[int, int, int, int]:
    """(row0, row1, col0, col1) half-open cell bounds of a sector."""
    sr, sc = divmod(sector, SECTORS_PER_SIDE)
    return sr * SECTOR_CELLS, (sr + 1) * SECTOR_CELLS, sc * SECTOR_CELLS, (sc + 1) * SECTOR_CELLS


def sector_center_m(sector: int) -> tuple[float, float]:
    """(x, y) in metres from the map's top-left corner of a sector's centre."""
    r0, r1, c0, c1 = sector_bounds(sector)
    return (c0 + c1) / 2 * CELL_SIZE_M, (r0 + r1) / 2 * CELL_SIZE_M
