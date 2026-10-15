"""Spread-engine physics checks added in the 2026-10-14 fix round (PROJECT.md §15, Fix A).

The audit found the old stochastic rule ran fronts 4× too fast with no wind. These tests pin the new
deterministic accumulator to Rothermel: a planar front must move at the Rothermel head and backing speed.
Noise is off unless a test says otherwise. Speeds are measured from cell ignition times (arrival-time fit),
over enough distance that the 1-minute recording resolution adds < 5 % error.
"""

import numpy as np
import pytest

from src.config import load_config
from src.contract import CellState
from src.env.threat import arrival_minutes
from src.fire.ros_field import RosTable, directional_ros
from tests.fire_helpers import make_fire

QUIET = {"spotting": {"enabled": False}, "spread": {"ros_noise_sigma": 0.0}}


def planar_speeds(fuel: str, wind: float, moisture: int, noise: float = 0.0, seed: int = 0) -> dict:
    """Ignite a full north-south line; return Rothermel and measured head (east) / back (west) speeds, m/min."""
    probe, _ = make_fire(
        size=8, fuel_key=fuel, moisture_class=moisture, wind_mps=wind, overrides={"fire": QUIET}
    )
    head_ros, back_ros = float(probe.ros[2, 4, 4]), float(probe.ros[6, 4, 4])
    # Measure over ≥ 20 min of travel each way (1-min timing resolution), at least 4 cells.
    n_head = int(np.clip(np.ceil(20 * head_ros / 30), 4, 60))
    n_back = int(np.clip(np.ceil(20 * back_ros / 30), 4, 60))
    width = n_back + n_head + 8
    overrides = {"fire": dict(QUIET, spread={"ros_noise_sigma": noise})}
    grid, _ = make_fire(
        size=width, fuel_key=fuel, moisture_class=moisture, wind_mps=wind, seed=seed, overrides=overrides
    )
    rows = slice(0, 16)  # a 16-row band is enough: the front is planar
    c0 = n_back + 4
    grid.ignite(np.arange(width), np.full(width, c0))
    t_ign = np.full((width, width), np.nan)
    t_ign[:, c0] = 0.0
    east, west = list(range(c0 + 2, c0 + 2 + n_head)), list(range(c0 - 2, c0 - 2 - n_back, -1))
    limit = 1.6 * max(n_head * 30 / head_ros, n_back * 30 / back_ros) + 60
    for t in range(1, int(limit) + 1):
        grid.step(1.0)
        lit = np.isin(grid.state, [CellState.BURNING, CellState.BURNED]) & np.isnan(t_ign)
        t_ign[lit] = t
        if not np.isnan(t_ign[rows, east + west]).any():
            break

    def fit(cols: list[int]) -> float:
        times = t_ign[rows, cols].mean(axis=0)
        assert not np.isnan(times).any(), "front stalled before reaching the measuring cells"
        return float(np.polyfit(times, np.abs(np.array(cols) - c0) * 30.0, 1)[0])

    return {"head_ros": head_ros, "back_ros": back_ros, "head": fit(east), "back": fit(west)}


@pytest.mark.parametrize("fuel", ["FM1", "FM4", "FM10"])
@pytest.mark.parametrize("wind", [0.0, 4.0, 8.0])
def test_planar_front_moves_at_rothermel_head_and_backing_speed(fuel, wind):
    """Planar front: head and backing speed match Rothermel (FM1, FM4, FM10 × 0/4/8 m/s).

    §15 asks for ±15 %; the engine reaches ±1 % (measured 2026-10-14), so the test holds it to ±5 %."""
    s = planar_speeds(fuel, wind, moisture=2)
    assert s["head"] == pytest.approx(s["head_ros"], rel=0.05)
    assert s["back"] == pytest.approx(s["back_ros"], rel=0.05)


def test_no_wind_point_fire_area_matches_a_circle():
    """No-wind circle: burned area after T within ±20 % of π(R·T)² (§15). An 8-neighbour grid gives an
    octagon of area 2√2/π ≈ 0.90 of the circle, so the test checks that exact value to ±5 %."""
    grid, _ = make_fire(size=61, fuel_key="FM4", moisture_class=2, wind_mps=0.0, overrides={"fire": QUIET})
    ros = float(grid.ros[0, 30, 30])
    grid.ignite(np.array([30]), np.array([30]))
    minutes = int(14 * 30 / ros)  # radius ≈ 14 cells, well inside the 61-cell map
    for _ in range(minutes):
        grid.step(1.0)
    area = np.isin(grid.state, [CellState.BURNING, CellState.BURNED]).sum() * 900.0
    circle = np.pi * (ros * minutes) ** 2
    assert area == pytest.approx(circle, rel=0.20)
    assert area == pytest.approx(2 * np.sqrt(2) / np.pi * circle, rel=0.05)


def test_ros_noise_keeps_the_mean_head_speed():
    """With noise on: mean head speed within ±10 % of noise-off."""
    quiet = planar_speeds("FM4", 4.0, moisture=2)["head"]
    noisy = np.mean([planar_speeds("FM4", 4.0, moisture=2, noise=0.15, seed=s)["head"] for s in range(4)])
    assert noisy == pytest.approx(quiet, rel=0.10)


@pytest.mark.parametrize(("fuel", "moisture"), [("FM8", 1), ("FM10", 2)])
def test_slow_fronts_do_not_stall(fuel, moisture):
    """Slow fronts don't stall: FM8 village and FM10 at no wind keep advancing (real residence times)."""
    grid, _ = make_fire(
        size=24, fuel_key=fuel, moisture_class=moisture, wind_mps=0.0, overrides={"fire": QUIET}
    )
    ros = float(grid.ros[0, 12, 12])
    grid.ignite(np.arange(24), np.full(24, 4))

    def front_position() -> float:
        """Mean over rows of (last lit column + progress of the next cell): grows smoothly, no rounding."""
        lit = np.isin(grid.state, [CellState.BURNING, CellState.BURNED])
        last = np.array([np.flatnonzero(row).max() for row in lit])
        return float(np.mean(last + grid.progress[np.arange(24), np.minimum(last + 1, 23)]))

    hour_marks = []
    for t in range(1, int(4 * 30 / ros * 1.3) + 1):
        grid.step(1.0)
        if t % 60 == 0:
            hour_marks.append(front_position())
    assert np.isin(grid.state[:, 8], [CellState.BURNING, CellState.BURNED]).all()  # 4 cells reached
    assert all(b > a for a, b in zip(hour_marks, hour_marks[1:], strict=False))  # advanced every hour


def test_fire_passes_from_fast_grass_into_slow_forest():
    """A short-burning grass cell must keep burning until its slow forest neighbour lights (it still has
    an unburned neighbour to push into), otherwise fire would stall at every grass→forest edge."""
    from src.fire.spread import FireGrid

    cfg = load_config({"fire": QUIET})
    table = RosTable(cfg["fire"])
    fuel = np.full((20, 40), table.fuel_index("FM1"), dtype=np.int8)
    fuel[:, 20:] = table.fuel_index("FM10")  # grass west, forest east
    flat = np.zeros((20, 40), dtype=np.float32)
    ros = directional_ros(table, fuel, np.ones((20, 40)), 2, 0.0, 270.0, flat, flat)
    grid = FireGrid(
        fuel >= 0, table.burn_minutes[fuel], np.zeros((20, 40), bool), cfg["fire"], np.random.default_rng(0)
    )
    grid.set_conditions(ros, 0.0, 270.0)
    grid.ignite(np.arange(20), np.full(20, 10))
    forest_ros = float(ros[2, 10, 30])
    for _ in range(int((10 * 30 / 1.4) + 4 * 30 / forest_ros * 1.3)):
        grid.step(1.0)
    assert np.isin(grid.state[:, 23], [CellState.BURNING, CellState.BURNED]).all()  # 4 cells into the forest


def test_interior_cells_burn_out_and_a_small_fire_goes_out():
    """Burn-out: a cell with no unburned neighbour left goes out after its flaming time, so fires can end."""
    grid, cfg = make_fire(size=9, fuel_key="FM1", moisture_class=2, wind_mps=0.0, overrides={"fire": QUIET})
    grid.state[:, :] = CellState.FIREBREAK  # a single grass cell surrounded by cut line
    grid.state[4, 4] = CellState.UNBURNED
    grid.ignite(np.array([4]), np.array([4]))
    flaming = cfg["fire"]["burn_minutes"]["grass"]
    for _ in range(flaming):
        grid.step(1.0)
    assert grid.is_out() and grid.state[4, 4] == CellState.BURNED


RING = [(4 + dr, 4 + dc) for dr in (-1, 0, 1) for dc in (-1, 0, 1) if dr or dc]  # neighbours of (4, 4)


def test_wet_ring_delays_the_fire_by_wet_time_plus_travel_time():
    """Water delays a fire, it does not stop it (team D1, 2026-10-15): a burning cell ringed by WET cells
    smoulders while they are wet, then spreads again. The side neighbour ignites ≈ wet time + d/ROS after the drop."""
    grid, cfg = make_fire(size=9, fuel_key="FM10", moisture_class=2, wind_mps=0.0, overrides={"fire": QUIET})
    grid.ignite(np.array([4]), np.array([4]))
    for r, c in RING:
        grid.apply_water(r, c)
    wet_min = cfg["fire"]["wet"]["duration_min"]
    assert (
        cfg["fire"]["burn_minutes"]["forest"] < wet_min
    )  # without the rule it would burn out before the water dries
    travel = 30.0 / float(grid.ros[2, 4, 5])  # east neighbour: d / ROS (ROS is stored at the target cell)
    t_ign = None
    for t in range(1, int(wet_min + 2 * travel) + 10):
        grid.step(1.0)
        if t <= wet_min:
            assert grid.state[4, 4] == CellState.BURNING  # smoulders next to the water
            assert (grid.state == CellState.BURNING).sum() == 1  # and nothing else lights while it is wet
        if t_ign is None and grid.state[4, 5] == CellState.BURNING:
            t_ign = t
    assert t_ign == pytest.approx(wet_min + travel, abs=2.0)


def test_smouldering_next_to_water_is_capped():
    """Water that never dries cannot keep a cell burning forever: the flaming + max_edge_burn_min cap ends it."""
    grid, cfg = make_fire(size=9, fuel_key="FM10", moisture_class=2, wind_mps=0.0, overrides={"fire": QUIET})
    grid.ignite(np.array([4]), np.array([4]))
    for r, c in RING:
        grid.apply_water(r, c, minutes=10_000)
    limit = cfg["fire"]["burn_minutes"]["forest"] + cfg["fire"]["spread"]["max_edge_burn_min"]
    for _ in range(limit - 1):
        grid.step(1.0)
    assert grid.state[4, 4] == CellState.BURNING
    grid.step(1.0)
    grid.step(1.0)
    assert grid.state[4, 4] == CellState.BURNED and grid.is_out()


def test_firebreak_ring_stops_the_fire_for_good():
    """FIREBREAK (crews' LINE) is the permanent barrier: the cell burns out after its flaming time and never spreads."""
    grid, cfg = make_fire(size=9, fuel_key="FM10", moisture_class=2, wind_mps=0.0, overrides={"fire": QUIET})
    grid.ignite(np.array([4]), np.array([4]))
    for r, c in RING:
        assert grid.make_firebreak(r, c)
    for _ in range(cfg["fire"]["burn_minutes"]["forest"] + 1):
        grid.step(1.0)
    assert grid.is_out() and grid.state[4, 4] == CellState.BURNED
    for _ in range(120):
        grid.step(1.0)
    assert all(grid.state[r, c] == CellState.FIREBREAK for r, c in RING)


def test_crown_run_is_rothermel_1991_multiple_of_fm10():
    """Crown proxy (Rothermel 1991): head = 3.34 × the FM10 surface ROS computed at midflame 0.4·U20 (U20 = U10/1.15).

    That is ≈ 8× our sheltered FM10 surface run (whose midflame wind is only 0.2·U10) — correct, team D2
    2026-10-15: the "3–4×" in the brief was relative to FM10 at the same open wind, not the sheltered run."""
    cfg = load_config()
    table = RosTable(cfg["fire"])
    f = table.fuel_index("FM10")
    fuel, flat = np.full((3, 3), f, dtype=np.int8), np.zeros((3, 3), dtype=np.float32)
    very_dry = table.moisture_names.index("very_dry")
    ros, crown = directional_ros(
        table, fuel, np.ones((3, 3)), very_dry, 10.0, 270.0, flat, flat, return_crown=True
    )
    assert crown.all()
    # Hand-worked (2026-10-14): U20 = 10 / 1.15 = 8.70 m/s → midflame 3.48 m/s → FM10 very dry
    # R0 = 0.428 m/min, φw = 18.37 → crown = 3.34 × 0.428 × 19.37 = 27.7 m/min.
    assert ros.max() == pytest.approx(27.67, abs=0.05)
    # Same-cell FM10 surface run with the crown's open midflame wind.
    mid = 0.4 * 10.0 / 1.15 * 196.850394
    surface_open = table.r0[f, very_dry, 2] * (
        1 + table.wind_c[f] * mid ** table.wind_b[f] * table.beta_ratio[f] ** (-table.wind_e[f])
    )
    assert 3.0 <= ros.max() / surface_open <= 4.0
    # And it switches off when the fuel is only "dry" or the wind is below 7 m/s.
    dry = table.moisture_names.index("dry")
    assert not table.crown_active(fuel, dry, 10.0).any()
    assert not table.crown_active(fuel, very_dry, 6.0).any()


def test_caps_hold_under_the_most_extreme_conditions():
    """Caps: no cell exceeds 120 m/min and the sub-steps needed fit in max_substeps (extreme moisture, 12 m/s, 60° slopes)."""
    cfg = load_config()
    table = RosTable(cfg["fire"])
    for key in table.fuel_keys:
        fuel = np.full((16, 16), table.fuel_index(key), dtype=np.int8)
        tan = np.full((16, 16), np.tan(np.radians(60.0)), dtype=np.float32)
        up = np.full((16, 16), 90.0, dtype=np.float32)  # uphill = east = downwind
        ros = directional_ros(table, fuel, np.full((16, 16), 1.3), 0, 12.0, 270.0, tan, up)
        assert ros.max() <= cfg["fire"]["caps"]["max_ros_m_min"] + 1e-4
    grid, _ = make_fire(
        size=32, fuel_key="FM1", moisture_class=0, wind_mps=12.0, slope_deg=60.0, upslope_deg=90.0
    )
    grid.ignite(np.arange(32), np.full(32, 2))
    assert grid.ros.max() <= 120.0 + 1e-4
    # Not vacuous: the sub-steps NEEDED for the configured Courant number must fit in the ones allowed.
    needed = int(np.ceil(grid.ros.max() / (cfg["fire"]["spread"]["max_courant"] * 30.0)))
    assert needed == cfg["fire"]["spread"]["max_substeps"]  # the cap needs exactly all of them


def test_threat_map_arrival_time_on_a_strip_is_distance_over_ros():
    """Threat map on a 1-D strip: arrival time = d / ROS, the same rule the spread engine now uses."""
    state = np.zeros((3, 20), dtype=np.uint8)
    state[1, 0] = CellState.BURNING
    ros = np.full((8, 3, 20), 2.0, dtype=np.float32)  # 2 m/min in every direction
    minutes = arrival_minutes(state, ros, np.zeros((3, 20), dtype=np.float32), horizon_min=1e6)
    assert minutes[1, 10] == pytest.approx(10 * 30.0 / 2.0)
    assert minutes[1, 19] == pytest.approx(19 * 30.0 / 2.0)


def test_only_flaming_cells_throw_embers():
    """Embers come from flaming combustion: cells past their flaming time (smouldering) never spot (review 2026-10-15)."""
    grid, cfg = make_fire(size=40, fuel_key="FM4", moisture_class=0, wind_mps=12.0)
    rows, cols = np.meshgrid(np.arange(10, 30), np.arange(10, 30), indexing="ij")
    grid.ignite(rows.ravel(), cols.ravel())  # 400 burning shrub cells (shrub is a spot source)
    flaming_throws = sum(grid._spotting(1.0).size for _ in range(50))
    grid.burn_age[:] = grid.burn_minutes + 1.0  # all of them past their flaming time
    smouldering_throws = sum(grid._spotting(1.0).size for _ in range(50))
    assert flaming_throws > 0 and smouldering_throws == 0


def test_wet_neighbour_the_fire_cannot_reach_does_not_keep_a_cell_burning():
    """Only a wet neighbour the cell could spread into (ROS toward it > 0) keeps it smouldering."""
    grid, cfg = make_fire(size=9, fuel_key="FM10", moisture_class=2, wind_mps=0.0, overrides={"fire": QUIET})
    grid.ignite(np.array([4]), np.array([4]))
    for r, c in RING:
        grid.apply_water(r, c)
        grid.ros[:, r, c] = 0.0  # e.g. wetter than the moisture of extinction
    for _ in range(cfg["fire"]["burn_minutes"]["forest"] + 1):
        grid.step(1.0)
    assert grid.state[4, 4] == CellState.BURNED
