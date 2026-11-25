"""Unit scripts (PROJECT.md §5.4) — timing, water, safety. Uses a bare fire grid, no env."""

import numpy as np
import pytest

from src.config import load_config
from src.contract import CellState, CrewMode, DroneMode, HeliMode, UnitStatus, sector_bounds, sector_of_cell
from src.units.base import WorldContext, cell_center
from src.units.crew import Crew
from src.units.drone import Drone
from src.units.helicopter import Helicopter
from tests.fire_helpers import make_fire


def make_ctx(grid, hour=10.0, dip=(0.0, -6000.0), base=(0.0, -12000.0), staging=(300.0, 300.0)):
    size = grid.state.shape[0]
    return WorldContext(
        fire=grid,
        elevation=np.zeros((size, size), dtype=np.float32),
        tan_slope=np.zeros((size, size), dtype=np.float32),
        upslope_deg=np.zeros((size, size), dtype=np.float32),
        fuel_category=np.full((size, size), "grass"),
        value=np.ones((size, size), dtype=np.float32),
        threat=np.zeros((size, size), dtype=np.float32),
        wind_speed_mps=0.0,
        wind_from_deg=270.0,
        hour=hour,
        t_min=0,
        staging_xy=staging,
        heli_base_xy=base,
        dip_sites_xy=np.array([dip]),
        water_points_xy=np.array([staging]),
        rng=np.random.default_rng(0),
    )


def run_minutes(units, ctx, minutes, fire_steps=False):
    for _ in range(minutes):
        # The env builds a new context every minute; here one is reused, so its per-minute caches are cleared.
        ctx._fire_gap = ctx._local_arrival = ctx._flame_length = ctx._standoff = ctx._road_escape = None
        for unit in units:
            unit.start_minute()  # as the env does every minute (per-minute paths, D122)
            unit.tick(ctx, 1.0)
        if fire_steps:
            ctx.fire.step(1.0)
        ctx.t_min += 1
        ctx.hour = (ctx.hour + 1 / 60) % 24


@pytest.fixture
def units_cfg():
    return load_config()["units"]


def test_helicopter_refill_cycle_time(units_cfg):
    """Helicopter refill cycle time = 2 × distance / speed + fill time (+ drop time)."""
    grid, _ = make_fire(size=128, overrides={"fire": {"burn_minutes": {"grass": 600}}})
    grid.ignite(np.arange(16, 32), np.full(16, 8))  # a long-burning column inside one sector
    target_x, target_y = cell_center(24, 8)
    ctx = make_ctx(grid, dip=(target_x, target_y - 6000.0))  # dip site 6 km north
    heli = Helicopter(0, 1, units_cfg["helicopter"], 0.0, (target_x, target_y))
    heli.set_order(sector_of_cell(24, 8, 128), HeliMode.DROP)
    drop_minutes = []
    for minute in range(1, 61):
        n_before = len(ctx.events)
        run_minutes([heli], ctx, 1)
        if any(e["type"] == "drop" for e in ctx.events[n_before:]):
            drop_minutes.append(minute)
    cfg = units_cfg["helicopter"]
    expected = (
        2 * 6000.0 / (cfg["speed_bucket_kmh"] * 1000 / 60) + cfg["fill_min"] + cfg["drop_min"]
    )  # ≈ 6.8 min
    assert len(drop_minutes) >= 5
    assert np.mean(np.diff(drop_minutes)) == pytest.approx(expected, abs=0.6)
    assert heli.airborne_min > 50  # flew the whole time (a cost in the reward)


def test_helicopter_flies_to_a_target_changed_on_arrival_before_dropping(units_cfg):
    """D182 (water audit 2026-11-15): the target re-checked on arrival can be another cell. The helicopter must fly there
    and drop on it, not drop from where it stands (seen once in 970 drops: 152 m off). The fake target rule gives cell A
    until the helicopter has reached A, then cell B 4 cells away (as in val_bentael_01_06, minute 250)."""
    grid, _ = make_fire(size=128)
    grid.ignite(np.array([60]), np.array([60]))
    a, b = (40, 40), (44, 41)
    ctx = make_ctx(grid, dip=(cell_center(*a)[0], cell_center(*a)[1] - 6000.0))
    heli = Helicopter(0, 1, units_cfg["helicopter"], 0.0, cell_center(40, 30))
    heli.set_order(sector_of_cell(*a, 128), HeliMode.DROP)
    switched = {"b": False}

    def fake_target(ctx):
        if (heli.x, heli.y) == cell_center(*a):  # the on-arrival re-check at A: from now on the rule picks B
            switched["b"] = True
        return b if switched["b"] else a

    heli.choose_target = fake_target
    drops = []
    original_drop = heli._drop

    def recorded_drop(ctx):
        drops.append(((heli.x, heli.y), tuple(heli.target_cell)))
        original_drop(ctx)

    heli._drop = recorded_drop
    for _ in range(5):
        n_before = len(ctx.events)
        run_minutes([heli], ctx, 1)
        if any(e["type"] == "drop" for e in ctx.events[n_before:]):
            break
    assert drops, "the helicopter never dropped"
    (hx, hy), target = drops[0]
    assert target == b and (hx, hy) == cell_center(*b), f"dropped from {hx, hy} on {target}, not over {b}"
    event = next(e for e in ctx.events if e["type"] == "drop")
    sigma = units_cfg["helicopter"]["aim_error_sigma_m"]
    miss = float(np.hypot(event["x"] - cell_center(*b)[0], event["y"] - cell_center(*b)[1]))
    assert miss <= 4 * sigma * np.sqrt(2), f"water landed {miss:.0f} m from the target cell centre"


def test_helicopter_is_grounded_at_night(units_cfg):
    grid, _ = make_fire(size=128)
    grid.ignite(np.array([64]), np.array([64]))
    ctx = make_ctx(grid, hour=18.5, base=(1920.0, -6000.0))
    heli = Helicopter(0, 1, units_cfg["helicopter"], 0.0, (1920.0, 1920.0))
    heli.set_order(sector_of_cell(64, 64, 128), HeliMode.DROP)
    run_minutes([heli], ctx, 30)
    assert heli.status == UnitStatus.GROUNDED
    assert (heli.x, heli.y) == (1920.0, -6000.0)
    assert not any(e["type"] == "drop" for e in ctx.events)


def test_helicopter_returns_to_refuel(units_cfg):
    cfg = dict(units_cfg["helicopter"], endurance_min=30)
    grid, _ = make_fire(size=128, overrides={"fire": {"burn_minutes": {"grass": 600}}})
    grid.ignite(np.arange(16, 32), np.full(16, 8))
    ctx = make_ctx(grid, base=(240.0, -4000.0))
    heli = Helicopter(0, 1, cfg, 0.0, (240.0, 720.0))
    heli.set_order(sector_of_cell(24, 8, 128), HeliMode.DROP)
    statuses = []
    for _ in range(40):
        run_minutes([heli], ctx, 1)
        statuses.append((heli.phase, heli.fuel_min))
    assert any(phase == "refueling" for phase, _ in statuses)
    assert min(fuel for _, fuel in statuses) > 0  # never ran dry


def test_crew_line_cuts_firebreak_on_edge_facing_fire(units_cfg):
    grid, _ = make_fire(size=128, overrides={"fire": {"spotting": {"enabled": False}}})
    grid.ignite(np.array([10]), np.array([40]))  # fire north of sector (row 2, col 2) = 18
    sector = 2 * 8 + 2
    r0, r1, c0, c1 = sector_bounds(sector, 128)
    ctx = make_ctx(grid, staging=cell_center(r1 - 1, c0))
    # A big crew (60 people → 4.2 m/min of grass line) so 90 min cut enough cells to check WHERE the line goes.
    crew = Crew(2, 1, dict(units_cfg["crew"], crew_size=60), 0.0, ctx.staging_xy)
    crew.set_order(sector, CrewMode.LINE)
    run_minutes([crew], ctx, 90)
    cut = np.argwhere(grid.state == CellState.FIREBREAK)
    assert len(cut) >= 5
    assert np.all(cut[:, 0] == r0)  # the north edge of the sector, facing the fire
    # rate = per-person × size (D148) → ≤ one 30 m cell per 30 / rate min (plus travel)
    assert len(cut) <= 90 / (30 / crew.line_rate("grass")) + 1


def test_line_rate_is_per_person_rate_times_crew_size(units_cfg):
    """D148: line rate = NWCG per-person rate × crew size; the hand crew is bigger than the engine crew."""
    engine = Crew(2, 1, units_cfg["crew"], 0.0, (0.0, 0.0))
    rates = units_cfg["crew"]["line_rate_per_person_m_per_min"]
    assert engine.line_rate("shrub") == pytest.approx(rates["shrub"] * units_cfg["crew"]["crew_size"])
    assert engine.line_rate("") == pytest.approx(min(rates.values()) * units_cfg["crew"]["crew_size"])
    hand = Crew(6, 1, units_cfg["handcrew"], 0.0, (0.0, 0.0))  # HandCrew inherits line_rate from Crew
    assert hand.line_rate("shrub") > engine.line_rate("shrub")


def test_crew_attack_uses_tank_then_refills(units_cfg):
    grid, _ = make_fire(
        size=128, overrides={"fire": {"burn_minutes": {"grass": 600}, "spotting": {"enabled": False}}}
    )
    grid.ignite(np.arange(40, 56), np.full(16, 40))
    ctx = make_ctx(grid, staging=cell_center(48, 30))
    cfg = {
        **units_cfg["crew"],
        "tank_L": 1500,
    }  # a small tank, so this short fire empties it (default 3,000 L, D100)
    crew = Crew(2, 1, cfg, 0.0, ctx.staging_xy)
    crew.set_order(sector_of_cell(48, 40, 128), CrewMode.ATTACK)
    run_minutes([crew], ctx, 40)
    sprays = [e for e in ctx.events if e["type"] == "spray"]
    tank, per_cell = cfg["tank_L"], cfg["water_per_cell_L"]
    assert len(sprays) >= tank // per_cell  # emptied at least one tank (7 cells)
    assert ctx.water_used_L == pytest.approx(len(sprays) * per_cell)
    assert crew.water_L <= tank


def test_crew_retreats_when_fire_is_close(units_cfg):
    grid, _ = make_fire(size=128)
    grid.ignite(np.array([64]), np.array([65]))
    ctx = make_ctx(grid, staging=cell_center(64, 30))
    crew = Crew(2, 1, units_cfg["crew"], 0.0, cell_center(64, 64))
    crew.set_order(sector_of_cell(64, 64, 128), CrewMode.LINE)
    run_minutes([crew], ctx, 3)
    r, c = int(crew.y // 30), int(crew.x // 30)
    assert max(abs(r - 64), abs(c - 65)) > units_cfg["crew"]["safety_radius_cells"]


def test_crew_never_retreats_into_another_part_of_the_fire(units_cfg):
    """Regression (2026-10-15): fire 2 cells east, a second burning block 4–9 cells west. Running straight away
    from the nearest fire (old rule) lands in the west block; the crew must pick a clear direction instead."""
    grid, _ = make_fire(size=128)
    grid.ignite(np.array([64]), np.array([66]))  # nearest fire: 2 cells east
    block_r, block_c = np.meshgrid(np.arange(58, 71), np.arange(55, 61), indexing="ij")
    grid.ignite(block_r.ravel(), block_c.ravel())  # second front to the west
    ctx = make_ctx(grid, staging=cell_center(64, 30))
    crew = Crew(2, 1, units_cfg["crew"], 0.0, cell_center(64, 64))
    crew.set_order(sector_of_cell(64, 64, 128), CrewMode.LINE)
    rows, cols = np.nonzero(grid.state == CellState.BURNING)
    old_x, old_y = crew._away_from_nearest(ctx, rows, cols)
    assert grid.state[int(old_y // 30), int(old_x // 30)] == CellState.BURNING  # the trap is real
    run_minutes([crew], ctx, 2)  # units only: the fire does not move
    r, c = int(crew.y // 30), int(crew.x // 30)
    assert grid.state[r, c] != CellState.BURNING
    assert np.maximum(np.abs(rows - r), np.abs(cols - c)).min() > units_cfg["crew"]["safety_radius_cells"]


def test_drone_scan_reveals_sector_and_swaps_battery(units_cfg):
    cfg = dict(
        units_cfg["drone"], endurance_min=10, enabled=True
    )  # v1 config disables drones; test the script
    grid, _ = make_fire(size=128)
    ctx = make_ctx(grid, staging=(100.0, 100.0))
    drone = Drone(4, 1, cfg, 0.0, ctx.staging_xy)
    drone.set_order(sector_of_cell(40, 40, 128), DroneMode.SCAN)
    seen = np.zeros((128, 128), dtype=bool)
    phases = []
    for _ in range(30):
        run_minutes([drone], ctx, 1)
        seen |= drone.revealed
        phases.append(drone.status)
    r0, r1, c0, c1 = sector_bounds(sector_of_cell(40, 40, 128), 128)
    assert seen[r0:r1, c0:c1].mean() > 0.9
    assert UnitStatus.REFILLING in phases  # battery swap happened
    assert drone.battery_min > 0


def test_effective_water_one_drop_puts_out_grass_two_for_forest(units_cfg):
    """D4: a 700 L drop delivers 350 effective litres → enough for a burning grass cell, half of a forest cell."""
    from src.fire.spread import FireGrid

    cfg = units_cfg["helicopter"]
    fire_cfg = load_config()["fire"]
    effective = cfg["bucket_L"] * cfg["delivery_efficiency"]
    for category, drops_needed in (("grass", 1), ("forest", 2)):
        need = fire_cfg["wet"]["extinguish_L"][category]
        grid = FireGrid(
            np.ones((3, 3), bool),
            np.full((3, 3), 20.0),
            np.zeros((3, 3), bool),
            fire_cfg,
            np.random.default_rng(0),
            extinguish_L=np.full((3, 3), need),
            edge_burn_cap=np.full((3, 3), 240.0),
        )
        grid.ignite(np.array([1]), np.array([1]))
        for drop in range(1, drops_needed + 1):
            out = grid.apply_water(1, 1, litres=effective)
            assert out == (drop == drops_needed)  # only the last drop puts it out
        assert grid.state[1, 1] == CellState.BURNED and grid.extinguished[1, 1]  # put out for good (D135)


def test_crew_cornered_at_the_window_edge_escapes_off_the_window(units_cfg):
    """Regression (2026-10-15): fire west, north and south of a crew on the east edge. The terrain continues past
    the 128×128 window, so the crew may leave it (off-window cells never burn) instead of waiting to be caught."""
    grid, _ = make_fire(size=128)
    grid.ignite(np.arange(55, 76), np.full(21, 124))  # wall of fire 3 cells west
    grid.ignite(np.full(4, 61), np.arange(124, 128))  # and fire north and south along the edge
    grid.ignite(np.full(4, 69), np.arange(124, 128))
    ctx = make_ctx(grid, staging=cell_center(64, 30))
    crew = Crew(2, 1, units_cfg["crew"], 0.0, cell_center(65, 127))
    crew.set_order(sector_of_cell(65, 120, 128), CrewMode.LINE)
    grid.ignite(np.array([65]), np.array([125]))  # fire 2 cells away → retreat
    run_minutes([crew], ctx, 3)  # units only
    assert crew.x >= 128 * 30  # left the window to the east
    assert not crew.caught
