"""Contract v3 — the shared constants both teammates build against (PROJECT.md §5 + §10).

v1 FROZEN on 2026-10-13; v2 (SIM-V2 Phase 2, 2026-10-22) decouples the physics window from the agent's grid:
the fire and the units run on a W × W window of 30 m cells (W = `scenario.window.cells` in configs, a multiple of
16, chosen by measurement: 128 or 192), the agent sees that window pooled 2 × 2 (W/2 × W/2: 64 or 96), and commands
go to 8 × 8 sectors of the window (W / 8 cells each). v2 also defines ESCAPE (initial attack failed): a burning
cell on the window border ends the episode (terminated) with the escape penalty. Phase 4 (D100, accepted
2026-10-29) amends v2 before the sim-v2 freeze: four unit types and 13 fixed slots (fleet max 3 · 4 · 3 · 3, D99);
absent slots are masked to one no-op action.
v3 (Phase 5, D221, 2026-11-24): the reward TERMS change (D216): + village exposure, + burning cell-minutes, the value
lost also counts water-put-out cells at a fraction, the escape term is the projected value in the fire's path.
Shapes, channels, slots, modes and the episode format are unchanged: a v3 episode reads exactly like a v2 one.
`web/src/contract.ts` mirrors the version number (3) and keeps the v1 window values the viewer was built on.
Changing anything here = PROJECT.md §16 row + CONTRACT_VERSION + 1 (see the `/contract-change` skill).
Tunable *numbers* (speeds, ROS parameters, the window size...) are NOT here; they live in `configs/*.yaml`.
"""

from __future__ import annotations

from enum import IntEnum

CONTRACT_VERSION = 3

# ---------------------------------------------------------------- space & time (§5.1)
CELL_SIZE_M = 30.0  # one physics cell = 30 m x 30 m
POOL = 2  # the agent's grid = the W x W physics window pooled in POOL x POOL blocks → (W/2) x (W/2)
SECTORS_PER_SIDE = 8  # commands go to 8 x 8 sectors of the window (W / 8 cells per side each)
N_SECTORS = SECTORS_PER_SIDE * SECTORS_PER_SIDE  # 64
WINDOW_CELLS_V1 = 128  # the v1 window: frozen viewer, scenario sets v1


def obs_cells(window_cells: int) -> int:
    """Side of the agent's grid for a window of window_cells (W / POOL). W must split into 8 sectors on both grids."""
    if window_cells % (POOL * SECTORS_PER_SIDE):
        raise ValueError(f"window {window_cells} is not a multiple of {POOL * SECTORS_PER_SIDE} cells")
    return window_cells // POOL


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
    """Channel order of the observation grid float32[14, W/2, W/2] (v1: [14, 128, 128])."""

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
# Pooling W x W → W/2 x W/2 (2 x 2 blocks): these channels take the MAX of their block, so one burning cell, a
# wet strip, the most urgent threat or a unit stays visible; every other channel takes the block MEAN.
MAX_POOLED_CHANNELS = (
    Channel.BURNING,
    Channel.WET,
    Channel.THREAT,
    Channel.HELI_POS,
    Channel.CREW_POS,
    Channel.DRONE_POS,
)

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
    "status_waiting", "status_refueling", "status_caught",  # Phase 4e
    "water", "fuel_or_battery", "sector", "mode",
]  # fmt: skip


def vec_size(n_slots: int) -> int:
    """Length of the status vector for a fleet with `n_slots` unit slots."""
    return len(VEC_GLOBAL_FIELDS) + n_slots * len(VEC_UNIT_FIELDS)


MOISTURE_SCENARIOS = ["very_dry", "dry", "moderate"]  # one-hot order in the vector


# ---------------------------------------------------------------- units & actions (§5.4, §5.6)
class UnitType(IntEnum):
    HELI = 0
    ENGINE = 1  # fire engine: truck + tank + crew, roads only (v1 "crew")
    HANDCREW = 2  # hand crew on foot, cuts firelines (v2, D100)
    DRONE = 3
    CREW = 1  # v1 name of ENGINE (an alias: UnitType.CREW is UnitType.ENGINE)


UNIT_TYPE_NAMES = ["heli", "engine", "handcrew", "drone"]  # names used in the episode file (v2)
UNIT_TYPE_NAMES_V1 = ["heli", "crew", "drone"]  # the frozen v1 viewer


class HeliMode(IntEnum):
    DROP = 0
    REFILL = 1
    HOLD = 2


class CrewMode(IntEnum):
    LINE = 0
    ATTACK = 1
    REFILL = 2
    RETREAT = 3


EngineMode = CrewMode  # v2 name; LINE = hose lay (wet line from the road), same order as v1


class HandCrewMode(IntEnum):
    LINE = 0  # cut a fireline along the sector edge that faces the fire
    RETREAT = 1  # walk back to the transport and wait at staging
    HOLD = 2  # stay where it is


class DroneMode(IntEnum):
    SCAN = 0
    HOLD = 1
    RETURN = 2


MODES: dict[UnitType, type[IntEnum]] = {
    UnitType.HELI: HeliMode,
    UnitType.ENGINE: EngineMode,
    UnitType.HANDCREW: HandCrewMode,
    UnitType.DRONE: DroneMode,
}
# The mode an absent slot is masked to (and the stand-down mode of a present unit before its first order).
NO_OP_MODE: dict[UnitType, int] = {
    UnitType.HELI: HeliMode.HOLD,
    UnitType.ENGINE: EngineMode.RETREAT,
    UnitType.HANDCREW: HandCrewMode.RETREAT,
    UnitType.DRONE: DroneMode.RETURN,
}


class UnitStatus(IntEnum):
    """Status one-hot order in the vector; lowercase names go in the episode file.

    0–4 are the v1 statuses. Phase 4e (D100 minimum) appends three, so the v1 order stays a prefix:
    WAITING = has an order it cannot carry out now (no road within reach, held back by the safety zone, nothing to drop
    on yet) · REFUELING = helicopter refuelling at its base (was shown as REFILLING) · CAUGHT = crew caught by the fire
    (was shown as GROUNDED, the night status of the helicopters).
    """

    IDLE = 0
    TRAVELING = 1
    WORKING = 2
    REFILLING = 3
    GROUNDED = 4
    WAITING = 5
    REFUELING = 6
    CAUGHT = 7


UNIT_STATUS_NAMES = [s.name.lower() for s in UnitStatus]
UNIT_STATUS_NAMES_V1 = UNIT_STATUS_NAMES[:5]  # the frozen v1 viewer

# v1 fleet: 2 helicopters, 2 crews, 2 drones (fixed slot order).
V1_FLEET = [UnitType.HELI, UnitType.HELI, UnitType.CREW, UnitType.CREW, UnitType.DRONE, UnitType.DRONE]

# v2 slot layout (D99 fleet max, D100): 13 fixed slots, grouped by type. An episode's fleet fills the first
# n slots of each group; the other slots are absent (masked to sector 0 + NO_OP_MODE, vec block all zeros).
FLEET_SLOTS: dict[UnitType, int] = {
    UnitType.HELI: 3,
    UnitType.ENGINE: 4,
    UnitType.HANDCREW: 3,
    UnitType.DRONE: 3,
}
FLEET_LAYOUT: list[UnitType] = [t for t, n in FLEET_SLOTS.items() for _ in range(n)]
N_SLOTS = len(FLEET_LAYOUT)  # 13


def fleet_slots(fleet: dict[UnitType, int]) -> list[int]:
    """Slots (indices into FLEET_LAYOUT) used by a fleet {type: count}, in slot order."""
    slots, start = [], 0
    for unit_type, n_max in FLEET_SLOTS.items():
        n = int(fleet.get(unit_type, 0))
        if not 0 <= n <= n_max:
            raise ValueError(f"{UNIT_TYPE_NAMES[unit_type]}: {n} units, the fleet allows 0-{n_max}")
        slots += range(start, start + n)
        start += n_max
    return slots


def action_nvec(fleet: list[UnitType]) -> list[int]:
    """MultiDiscrete sizes: for every slot, (sector 0-63, mode)."""
    nvec: list[int] = []
    for unit_type in fleet:
        nvec += [N_SECTORS, len(MODES[unit_type])]
    return nvec


ACTION_NVEC_V1 = action_nvec(V1_FLEET)  # [64,3, 64,3, 64,4, 64,4, 64,3, 64,3]
ACTION_NVEC = action_nvec(FLEET_LAYOUT)  # v2: [64,3]×3 + [64,4]×4 + [64,3]×3 + [64,3]×3 = 26 dims, 875 logits

# ---------------------------------------------------------------- reward (§5.6)
# Terms are contract; their weights below are the v1 defaults (configs/reward.yaml may
# override them for sensitivity analysis, but not add or remove terms).
# v2 terms (configs/reward.yaml `scheme: contract_v2`); v3 (D221) = the Phase 5 terms (D216, `scheme: phase5`).
_REWARD_TERMS_V2 = ["value_lost", "heli_flight_min", "crew_caught", "fire_out_bonus", "escape"]
REWARD_TERMS = [
    "value_lost",
    "village_exposure",
    "burning_cells",
    "heli_flight_min",
    "crew_caught",
    "fire_out_bonus",
    "escape",
]
GAMMA = 0.99

# Value weights per protected class (§5.2, 🔴 draft — tune via configs/tiles.yaml).
VALUE_CLASSES = ["village", "cedar", "farm", "forest", "shrub", "grass"]
VALUE_WEIGHTS_V1 = {"village": 100.0, "cedar": 50.0, "farm": 20.0, "forest": 1.0, "shrub": 0.5, "grass": 0.3}

# `info` keys returned by env.step (§5.6)
INFO_KEYS = [
    "burned_ha",
    "value_lost",
    "water_used_L",
    "flight_min",
    "crew_min",
    "fire_out",
    "escaped",
    "units",
]

# ---------------------------------------------------------------- episode file (§10.2)
# Episode format v2 (Phase 4g, D100 / D122; docs/audit/simv2/phase4_design.md §4): the one interface Python → web viewer.
# Additions to contract v2 (no version bump, as D102/D120). The frozen v1 viewer reads the v1 lists (_V1).
EPISODE_FORMAT_VERSION = 2
EPISODE_TOP_KEYS_V1 = ["contract_version", "header", "frames"]
EPISODE_HEADER_KEYS_V1 = ["map_id", "policy", "seed", "config", "start_hour"]
EPISODE_FRAME_KEYS_V1 = ["t", "fire", "units", "events", "wind", "metrics"]
EPISODE_TOP_KEYS = ["format_version", "contract_version", "header", "frames", "ending"]
# v1 header keys kept (map_id, config: older readers and the phase-0 tools); the rest is the v2 header.
EPISODE_HEADER_KEYS = EPISODE_HEADER_KEYS_V1 + [
    "run_id", "sim_version", "config_hash", "git_commit", "map", "frame_min", "decision_every_min", "max_min",
    "weather", "fleet", "places", "statuses",
]  # fmt: skip
EPISODE_FRAME_KEYS = EPISODE_FRAME_KEYS_V1  # every frame
EPISODE_FRAME_OPTIONAL_KEYS = ["decision"]  # only on decision minutes
EPISODE_UNIT_KEYS = ["id", "type", "x", "y", "status", "order", "path", "target", "water_L", "fuel", "reason"]
# stopped = the recording script ended the episode early (a short demo / direction check), not the simulation
EPISODE_ENDING_REASONS = ["fire_out", "escaped", "time_limit", "stopped"]
EVENT_TYPES = [
    "drop",
    "spray",
    "firebreak",
    "spot",
    "ignite",
    "caught",
    "wind_shift",
    "escape",
    "extinguish",
]  # v2: + escape; + extinguish (D135, Batch 1 2026-11-08: water put a BURNING cell out → BURNED for good)


def sector_cells(n_cells: int) -> int:
    """Side of one sector in cells of an n_cells x n_cells grid (window: W / 8; agent grid: W / 16)."""
    if n_cells % SECTORS_PER_SIDE:
        raise ValueError(f"a {n_cells}-cell grid does not split into {SECTORS_PER_SIDE} equal sectors")
    return n_cells // SECTORS_PER_SIDE


def cell_index(row: int, col: int, n_cells: int) -> int:
    """Flat cell index used in the episode file: row * n_cells + col."""
    return row * n_cells + col


def sector_of_cell(row: int, col: int, n_cells: int) -> int:
    """Sector id (0-63, row-major) that contains a cell of an n_cells x n_cells grid."""
    side = sector_cells(n_cells)
    return (row // side) * SECTORS_PER_SIDE + (col // side)


def sector_bounds(sector: int, n_cells: int) -> tuple[int, int, int, int]:
    """(row0, row1, col0, col1) half-open cell bounds of a sector of an n_cells x n_cells grid."""
    side = sector_cells(n_cells)
    sr, sc = divmod(sector, SECTORS_PER_SIDE)
    return sr * side, (sr + 1) * side, sc * side, (sc + 1) * side


def sector_center_m(sector: int, n_cells: int) -> tuple[float, float]:
    """(x, y) in metres from the window's top-left corner of a sector's centre (window of n_cells cells)."""
    r0, r1, c0, c1 = sector_bounds(sector, n_cells)
    return (c0 + c1) / 2 * CELL_SIZE_M, (r0 + r1) / 2 * CELL_SIZE_M
