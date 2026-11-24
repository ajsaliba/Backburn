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
# MECHANISM: QUIET + the target-fuel smoulder rule off (D67). For tests of the accumulator's own speeds and of the
# per-fuel cap backstop: with X = 120 a front slower than ~30 m per (flaming + 120) min is abandoned on purpose
# (timber backing against >= 2 m/s wind, calm village creep), which those tests are not about. The rule itself is
# tested in tests/test_smoulder_rule.py.
MECHANISM = {"spotting": {"enabled": False}, "spread": {"ros_noise_sigma": 0.0, "max_front_wait_min": None}}


def planar_speeds(fuel: str, wind: float, moisture: int, noise: float = 0.0, seed: int = 0) -> dict:
    """Ignite a full north-south line; return Rothermel and measured head (east) / back (west) speeds, m/min."""
    probe, _ = make_fire(
        size=8, fuel_key=fuel, moisture_class=moisture, wind_mps=wind, overrides={"fire": MECHANISM}
    )
    head_ros, back_ros = float(probe.ros[2, 4, 4]), float(probe.ros[6, 4, 4])
    # Measure over ≥ 20 min of travel each way (1-min timing resolution), at least 4 cells.
    n_head = int(np.clip(np.ceil(20 * head_ros / 30), 4, 60))
    n_back = int(np.clip(np.ceil(20 * back_ros / 30), 4, 60))
    width = n_back + n_head + 8
    overrides = {"fire": dict(MECHANISM, spread={"ros_noise_sigma": noise, "max_front_wait_min": None})}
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


def grid_polygon_area_ratio(n_dirs: int) -> float:
    """Area of the no-wind fire polygon / the circle through its corners: the fire reaches distance R·T along each of
    the n_dirs ray directions and fills the convex polygon between them (minimum travel time on the grid).
    8 directions → octagon 2√2/π = 0.900; 16 directions (S2) → 16-gon 0.972."""
    from src.fire.terrain import neighbourhood

    bearings = np.sort(np.radians(neighbourhood(n_dirs)[1]))
    gaps = np.diff(np.append(bearings, bearings[0] + 2 * np.pi))
    return float(0.5 * np.sin(gaps).sum() / np.pi)


def test_no_wind_point_fire_area_matches_a_circle():
    """No-wind circle: burned area after T within ±20 % of π(R·T)² (§15), and within ±5 % of the exact polygon of the
    grid (16 neighbours: a 16-gon, 0.972 of the circle). The slanted 16-gon edges are drawn as whole-cell staircases,
    which costs ~0.5 cell of radius (measured 0.94 at R = 14 cells, 0.956 at R = 34), hence ±5 %, not less."""
    grid, _ = make_fire(size=61, fuel_key="FM4", moisture_class=2, wind_mps=0.0, overrides={"fire": QUIET})
    ros = float(grid.ros[0, 30, 30])
    grid.ignite(np.array([30]), np.array([30]))
    minutes = int(14 * 30 / ros)  # radius ≈ 14 cells, well inside the 61-cell map
    for _ in range(minutes):
        grid.step(1.0)
    area = np.isin(grid.state, [CellState.BURNING, CellState.BURNED]).sum() * 900.0
    circle = np.pi * (ros * minutes) ** 2
    assert area == pytest.approx(circle, rel=0.20)
    expected = grid_polygon_area_ratio(int(load_config()["fire"]["spread"]["neighbours"])) * circle
    assert area == pytest.approx(expected, rel=0.05)


def test_ros_noise_keeps_the_mean_head_speed():
    """With noise on: mean head speed within ±10 % of noise-off."""
    quiet = planar_speeds("FM4", 4.0, moisture=2)["head"]
    noisy = np.mean([planar_speeds("FM4", 4.0, moisture=2, noise=0.15, seed=s)["head"] for s in range(4)])
    assert noisy == pytest.approx(quiet, rel=0.10)


@pytest.mark.parametrize(("fuel", "moisture"), [("FM8", 1), ("FM10", 2)])
def test_slow_fronts_do_not_stall(fuel, moisture):
    """Slow fronts don't stall: FM8 village and FM10 at no wind keep advancing (real residence times)."""
    grid, _ = make_fire(
        size=24, fuel_key=fuel, moisture_class=moisture, wind_mps=0.0, overrides={"fire": MECHANISM}
    )
    ros = float(grid.ros[0, 12, 12])
    grid.ignite(np.arange(24), np.full(24, 4))

    def front_position() -> float:
        """Mean over rows of (last lit column + progress of the next cell's EAST-going front): grows smoothly.

        The east-going front (direction 2) is the planar front itself. The max over all directions is not used: with
        16 neighbours a knight front from 2 columns back (67 m) can outlast its source's smoulder cap and freeze, so
        that maximum can plateau for an hour while the real front keeps moving (found 2026-10-18)."""
        lit = np.isin(grid.state, [CellState.BURNING, CellState.BURNED])
        last = np.array([np.flatnonzero(row).max() for row in lit])
        return float(np.mean(last + grid.edge_progress[2, np.arange(24), np.minimum(last + 1, 23)]))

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
        fuel >= 0, table.burn_minutes[fuel], np.zeros((20, 40), bool), cfg["fire"], np.random.default_rng(0),
        edge_burn_cap=table.max_edge_burn[fuel],
    )  # fmt: skip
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


@pytest.mark.parametrize("fade_fraction", [0.0, 1 / 3])
def test_wet_ring_delays_the_fire_by_wet_time_plus_travel_time(fade_fraction):
    """Wetting delays a fire (team D1, 2026-10-15): a burning cell ringed by WET cells smoulders while they are wet,
    then spreads again. Without fade the side neighbour ignites ≈ wet time + d/ROS after the drop. With the D135 fade
    (spread into the drying cell rises 0 → 1 over the last F = fade_fraction·k minutes) the front gets ∫ = F/2 minutes
    of full-rate progress early, so it ignites ≈ k + d/ROS − F/2 (d/ROS > F/2 here).
    The wet time is pinned to 30 min: with the default 90 min a slow forest source next to water is past the
    target-fuel smoulder limit (max_front_wait_min) when the water dries and burns out — measured, by design.
    D183: this checks the delay MECHANISM with the flat 120 min allowance (`wet_smoulder_by_fuel=False`). With forest's
    own 60 min this windless source (d/ROS ≈ 84 min) cannot wait for the water and burns out, as the next tests check."""
    quiet = {**QUIET, "wet": {"duration_min": 30, "fade_fraction": fade_fraction}}
    grid, cfg = make_fire(size=9, fuel_key="FM10", moisture_class=2, wind_mps=0.0, overrides={"fire": quiet},
                          wet_smoulder_by_fuel=False)  # fmt: skip
    grid.ignite(np.array([4]), np.array([4]))
    for r, c in RING:
        grid.apply_water(r, c)
    wet_min = cfg["fire"]["wet"]["duration_min"]
    fade_min = wet_min * fade_fraction
    assert (
        cfg["fire"]["burn_minutes"]["forest"] < wet_min
    )  # without the rule it would burn out before the water dries
    travel = 30.0 / float(grid.ros[2, 4, 5])  # east neighbour: d / ROS (ROS is stored at the target cell)
    t_ign = None
    for t in range(1, int(wet_min + 2 * travel) + 10):
        grid.step(1.0)
        if t <= wet_min:
            assert grid.state[4, 4] == CellState.BURNING  # smoulders next to the water
        if t <= wet_min - fade_min:
            assert (grid.state == CellState.BURNING).sum() == 1  # and nothing else lights while fully wet
        if t_ign is None and grid.state[4, 5] == CellState.BURNING:
            t_ign = t
    assert t_ign == pytest.approx(wet_min + travel - fade_min / 2, abs=2.0), (
        f"t_ign {t_ign}, travel {travel:.1f}"
    )


def test_smouldering_next_to_water_is_capped():
    """Water that never dries cannot keep a cell burning forever: the flaming + max_edge_burn_min[forest] cap ends it.
    The backstop is tested with the target-fuel smoulder rule off (MECHANISM): with it on, D1 revised (D135) already
    lets this source burn out at its flaming time (see the next test)."""
    grid, cfg = make_fire(
        size=9, fuel_key="FM10", moisture_class=2, wind_mps=0.0, overrides={"fire": MECHANISM}
    )
    grid.ignite(np.array([4]), np.array([4]))
    for r, c in RING:
        grid.apply_water(r, c, minutes=10_000)
    limit = cfg["fire"]["burn_minutes"]["forest"] + cfg["fire"]["spread"]["max_edge_burn_min"]["forest"]
    for _ in range(limit - 1):
        grid.step(1.0)
    assert grid.state[4, 4] == CellState.BURNING
    grid.step(1.0)
    grid.step(1.0)
    assert grid.state[4, 4] == CellState.BURNED and grid.is_out()


def test_source_next_to_long_wet_strip_burns_out_d1_revised():
    """D1 revised (D135, 2026-11-08): a burning cell next to WET cells smoulders only while it could still reach them
    (wet time left + travel) within flaming + its fuel's smoulder allowance (D183: forest 60 min; was the flat
    max_front_wait_min 120). With the default 90 min wet ring a forest source cannot,
    so it burns out at its flaming time and the wetted cells never ignite (the water holds)."""
    grid, cfg = make_fire(size=9, fuel_key="FM10", moisture_class=2, wind_mps=0.0, overrides={"fire": QUIET})
    grid.ignite(np.array([4]), np.array([4]))
    for r, c in RING:
        grid.apply_water(r, c)
    flaming = cfg["fire"]["burn_minutes"]["forest"]
    for _ in range(flaming + 1):
        grid.step(1.0)
    assert grid.state[4, 4] == CellState.BURNED and grid.is_out()
    for _ in range(cfg["fire"]["wet"]["duration_min"] + 30):
        grid.step(1.0)
    assert not (grid.state == CellState.BURNING).any()  # the ring dried with no fire left to light it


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


def test_pooled_threat_map_matches_the_fine_one_on_uniform_fuel():
    """D88: on 60 m blocks the arrival time is still distance / ROS (the 60 m map, repeated to 30 m, differs from the
    30 m map by at most one block of travel), and a firebreak line still stops it."""
    from src.env.threat import pooled_inputs, threat_map

    state = np.zeros((8, 40), dtype=np.uint8)
    state[:, :2] = CellState.BURNING
    ros = np.full((16, 8, 40), 2.0, dtype=np.float32)
    wet = np.zeros((8, 40), dtype=np.float32)
    fine = arrival_minutes(state, ros, wet, horizon_min=1e6)
    coarse = arrival_minutes(*pooled_inputs(state, ros, wet, 2), 1e6, 60.0)
    assert coarse[2, 10] == pytest.approx(10 * 60.0 / 2.0)  # block 10 = cells 20-21, burning edge = block 0
    assert np.abs(coarse.repeat(2, 0).repeat(2, 1) - fine).max() <= 60.0 / 2.0
    state[:, 30:32] = CellState.FIREBREAK  # a 2-cell line = one full block column of non-fuel
    pooled = threat_map(state, ros, wet, horizon_min=1e6, pool=2)
    assert pooled.shape == state.shape and (pooled[:, 32:] == 0.0).all() and (pooled[:, :2] == 1.0).all()


def test_only_flaming_cells_throw_embers():
    """Embers come from flaming combustion: cells past their flaming time (smouldering) never spot (review 2026-10-15)."""
    grid, cfg = make_fire(size=40, fuel_key="FM4", moisture_class=0, wind_mps=12.0)
    rows, cols = np.meshgrid(np.arange(10, 30), np.arange(10, 30), indexing="ij")
    grid.ignite(rows.ravel(), cols.ravel())  # 400 burning shrub cells (shrub is a spot source)
    flaming_throws = sum(grid._spotting(1.0).size for _ in range(50))
    grid.burn_age[:] = grid.burn_minutes + 1.0  # all of them past their flaming time
    smouldering_throws = sum(grid._spotting(1.0).size for _ in range(50))
    assert flaming_throws > 0 and smouldering_throws == 0


def test_only_crown_cells_spot_far():
    """Phase 1b (team 2026-10-21): crown-fire cells throw embers up to spotting.crown_max_cells (20 = 600 m) downwind;
    surface cells keep min_cells..max_cells (2-5). One burning cell, wind from the west, landing columns counted."""

    def landing_distances(crown: bool) -> np.ndarray:
        grid, cfg = make_fire(size=60, fuel_key="FM10", moisture_class=0, wind_mps=12.0, wind_from_deg=270.0)
        grid.ignite(np.array([30]), np.array([5]))
        grid.crown[30, 5] = crown
        landed = []
        for _ in range(20000):  # ~0.004 throws per minute: enough landings to see the far tail
            for flat in grid._spotting(1.0):
                landed.append(flat % 60 - 5)  # columns east (downwind) of the source
                grid.state.ravel()[flat] = CellState.UNBURNED  # keep the target free for the next throws
        return np.array(landed), cfg

    surface, cfg = landing_distances(False)
    crown, _ = landing_distances(True)
    spot = cfg["fire"]["spotting"]
    assert surface.size > 20 and crown.size > 20
    assert surface.max() <= spot["max_cells"] + 1  # +1: lateral scatter rounding
    assert crown.max() > spot["max_cells"] + 1 and crown.max() <= spot["crown_max_cells"] + 1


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


# ------------------------------------------------------------------ SIM-V2 Phase 1 (2026-10-18): 16 neighbours, S10
# Measurement helpers are shared with scripts/diag_fire_direction.py, so the report and the tests use one definition.
from scripts.diag_fire_direction import direction_case, shape_case  # noqa: E402

# Anderson L/B that a 16-direction grid cannot reach: the ellipse's widest point is less than 26.6° off the head.
# Measured 2026-10-18 (FM4 5 m/s 1.28×, FM1 10 m/s 1.71×, FM4 10 m/s 2.63× of Anderson; 8 neighbours: 2.02/2.85/2.63).
GRID_TOO_NARROW = (
    "16-direction grid cannot reach L/B > ~4 (widest point < 26.6° off the head); "
    "accepted limitation (team 2026-10-21, D68, PROJECT.md §8.1 L3)"
)


@pytest.mark.parametrize("fuel", ["FM1", "FM4"])
@pytest.mark.parametrize("wind", [2.0, 5.0, 10.0])
def test_every_direction_spreads_at_its_ellipse_rate(fuel, wind):
    """S2: along all 16 compass rays the fire advances at ≥ 80 % of the rate its ellipse gives for that direction
    (head, flanks and back included). With 8 neighbours the rays 26.6° off the head ran at 59–83 % (2026-10-18)."""
    case = direction_case(fuel, wind)
    for ray in case["rays"]:
        assert ray["cells"] >= 1, f"no cell lit along {ray['bearing']}°"
        assert ray["ratio"] >= 0.8, (
            f"{fuel} {wind} m/s: {ray['bearing']}° at {ray['ratio']:.2f} of the ellipse rate"
        )


@pytest.mark.parametrize(
    ("fuel", "wind"),
    [
        ("FM1", 2.0),
        ("FM1", 5.0),
        pytest.param("FM1", 10.0, marks=pytest.mark.xfail(strict=True, reason=GRID_TOO_NARROW)),
        ("FM4", 2.0),
        ("FM4", 5.0),  # D215: with the WAF on the 20-ft wind its L/B is reachable on the 16-direction grid
        pytest.param("FM4", 10.0, marks=pytest.mark.xfail(strict=True, reason=GRID_TOO_NARROW)),
    ],
)
def test_fire_shape_matches_anderson_length_to_breadth(fuel, wind):
    """Point fire on flat uniform fuel: burned length / width within ±25 % of the Anderson (1983) L/B of its own
    ellipse. The three high-L/B cases are marked xfail (strict): they document a known limit, and the test turns red
    the day a change makes them pass, so the marker gets removed."""
    case = shape_case(fuel, wind)
    assert not case["touches_grid_edge"]
    assert case["ratio"] == pytest.approx(1.0, abs=0.25), (
        f"{fuel} {wind} m/s: L/B {case['lb_measured']} vs Anderson {case['lb_anderson']}"
    )


@pytest.mark.parametrize(("fuel", "wind"), [("FM1", 5.0), ("FM4", 5.0), ("FM1", 10.0)])
def test_head_along_a_knight_bearing_runs_at_rothermel_speed(fuel, wind):
    """Wind blowing exactly along a knight direction (to 63.4°): the head moves at the head ROS (±5 %).
    Regression: with a fire box only 1 cell larger than the fire, knight targets just outside it were skipped and
    this head ran at 41–52 % of its speed (found 2026-10-18)."""
    grid, _ = make_fire(size=121, fuel_key=fuel, moisture_class=2, wind_mps=wind, wind_from_deg=243.4349,
                        overrides={"fire": QUIET})  # fmt: skip
    r0, c0 = 100, 10
    grid.ignite(np.array([r0]), np.array([c0]))
    head = float(grid.ros[9].max())  # direction 9 = (-1, +2): 1 north, 2 east = 63.4°
    n, t_n = 0, 0
    for t in range(1, 400):
        grid.step(1.0)
        while n < 45 and grid.state[r0 - n - 1, c0 + 2 * (n + 1)] in (CellState.BURNING, CellState.BURNED):
            n, t_n = n + 1, t
        if n == 45:
            break
    assert n == 45, "the head never got 45 knight steps out"
    assert n * 30.0 * np.sqrt(5) / t_n == pytest.approx(head, rel=0.05)


@pytest.mark.parametrize("barrier", [CellState.FIREBREAK, CellState.NONFUEL])
def test_knight_moves_do_not_jump_a_one_cell_line(barrier):
    """A knight move passes between two cells; it may not cross a 1-cell firebreak line or road (spotting off).
    A straight north–south line with a strong west wind pushing the fire at it: nothing east of it ever burns."""
    grid, _ = make_fire(size=40, fuel_key="FM1", moisture_class=1, wind_mps=10.0, overrides={"fire": QUIET})
    grid.state[:, 20] = barrier
    grid.ignite(np.arange(40), np.full(40, 5))
    for _ in range(240):
        grid.step(1.0)
    assert np.isin(
        grid.state[:, 15:20], [CellState.BURNING, CellState.BURNED]
    ).all()  # the fire did reach the line
    assert not np.isin(grid.state[:, 21:], [CellState.BURNING, CellState.BURNED]).any()


@pytest.mark.parametrize(("fuel", "wind", "slope"), [("FM1", 2.0, 15.0), ("FM4", 3.0, 15.0)])
def test_wind_and_slope_at_an_angle_lean_at_the_vector_sum(fuel, wind, slope):
    """Phase 0 on synthetic ground: a crossing wind (blowing east) on a slope rising north. The fire leans at the
    Rothermel vector sum atan2(φw, φs) ± 15° — chosen so that direction is NOT one of the 16 grid directions
    (34.8° and 79.9°, 8–10° from the nearest)."""
    from src.fire.rothermel import MPS_TO_FT_PER_MIN

    table = RosTable(load_config({"fire": QUIET})["fire"])
    f = table.fuel_index(fuel)
    mid = wind * table.waf[f] * MPS_TO_FT_PER_MIN
    phi_w = table.wind_c[f] * mid ** table.wind_b[f] * table.beta_ratio[f] ** (-table.wind_e[f])
    phi_s = table.slope_k[f] * np.tan(np.radians(slope)) ** 2
    expected = float(np.degrees(np.arctan2(phi_w, phi_s)))
    grid, _ = make_fire(size=91, fuel_key=fuel, moisture_class=2, wind_mps=wind, wind_from_deg=270.0,
                        slope_deg=slope, upslope_deg=0.0, overrides={"fire": QUIET})  # fmt: skip
    rc = (75, 15)  # start low-left: the fire runs up-right
    grid.ignite(np.array([rc[0]]), np.array([rc[1]]))
    for _ in range(600):
        grid.step(1.0)
        rows, cols = np.nonzero(np.isin(grid.state, [CellState.BURNING, CellState.BURNED]))
        if rc[0] - rows.min() >= 30 or cols.max() - rc[1] >= 30:
            break
    east, north = cols.mean() - rc[1], rc[0] - rows.mean()
    lean = float(np.degrees(np.arctan2(east, north)))
    assert abs(lean - expected) <= 15.0, f"lean {lean:.1f}° vs vector sum {expected:.1f}°"


def test_phase0_real_terrain_run_leans_between_wind_and_slope():
    """The Phase 0 run (chouf_01 · seed 3 · do-nothing, re-played and checked against its recording, wind walk off):
    lean at 60 min within ±15° of the wind+slope vector sum at the ignition (~11°), and by 360 min every one of 16
    compass sectors has burned (8 neighbours: lean 18°, 7 → 0 empty sectors; diag_fire_direction.py 2026-10-18)."""
    from scripts.diag_fire_direction import phase0_lean

    res = phase0_lean({"scenario": {"wind": {"walk": {"enabled": False}}}})
    assert abs(res["at_min"][60]["lean_minus_expected"]) <= 15.0, res["at_min"][60]
    assert res["at_min"][360]["empty_sectors_of_16"] == 0


@pytest.mark.parametrize(("category", "fuel"), [("grass", "FM1"), ("forest", "FM10")])
def test_smoulder_cap_is_per_fuel(category, fuel):
    """S10: a cell kept burning only by a hopelessly slow neighbour goes out flaming time + max_edge_burn_min[its fuel]
    minutes after it lit (grass 2 + 180, forest 20 + 360 with the 2026-10-18 numbers) — grass no longer 6 h."""
    grid, cfg = make_fire(
        size=9, fuel_key=fuel, moisture_class=2, wind_mps=0.0, overrides={"fire": MECHANISM}
    )
    grid.ros[:] = 0.001  # every neighbour would take ~30,000 min to light: only the cap can end the source
    grid.max_ros[:] = 0.001
    grid.ignite(np.array([4]), np.array([4]))
    limit = cfg["fire"]["burn_minutes"][category] + cfg["fire"]["spread"]["max_edge_burn_min"][category]
    for _ in range(limit - 1):
        grid.step(1.0)
    assert grid.state[4, 4] == CellState.BURNING
    grid.step(1.0)
    grid.step(1.0)
    assert grid.state[4, 4] == CellState.BURNED
