"""Batch 1 Step 2b (D139, D140): flame length from the Rothermel values, direct-attack limits, the truck's stand-off that
follows the flames, an open road out, roadside-only hose work in strong wind, and hand crews brought by road.
"""

from __future__ import annotations

import numpy as np
import pytest

from src.config import load_config
from src.contract import CELL_SIZE_M, CellState, CrewMode, HandCrewMode, sector_of_cell
from src.fire.ros_field import BTU_PER_FT2_TO_KJ_PER_M2
from src.fire.rothermel import fuel_model_from_config, ros_m_per_min, rothermel
from src.mapprep.roads import MINOR
from src.units.base import cell_center, cell_of
from src.units.engine import Engine
from src.units.handcrew import HandCrew
from src.units.pathing import GroundRouter
from src.units.roadgraph import RoadGraph
from tests.fire_helpers import make_fire
from tests.test_engine_hose import COL, CREW, LONG_BURN, ROAD_ROW, UNITS, _parked_engine
from tests.test_units import make_ctx, run_minutes

# Anderson (1982) GTR-INT-122: flame length in feet, 8 % dead fuel, 100 % live, 5 mph midflame wind (same conditions as
# tests/test_rothermel.py). The published values are rounded to about 1 ft, and flame length follows the ROS, whose own
# check against the same table allows 15 %; the same tolerance applies here.
ANDERSON_1982_FLAME_FT = {"FM1": 4, "FM2": 6, "FM4": 19, "FM6": 6, "FM8": 1, "FM9": 2.6, "FM10": 4.8}


@pytest.mark.parametrize("key", ANDERSON_1982_FLAME_FT)
def test_flame_length_matches_anderson_1982_table(key):
    """Byram's L = 0.0775 I^0.46 with I = I_R · (384 / sigma) · R reproduces Anderson's published flame lengths."""
    fire_cfg = load_config()["fire"]
    constants, line = fire_cfg["rothermel"], fire_cfg["fireline"]
    fuel = fuel_model_from_config(key, fire_cfg["fuel_models"][key], constants)
    result = rothermel(fuel, (0.08, 0.08, 0.08, 1.0), constants)
    heat = result.reaction_intensity * line["residence_time_min_ft"] / result.sigma * BTU_PER_FT2_TO_KJ_PER_M2
    intensity = heat * ros_m_per_min(result, midflame_mps=5 * 0.44704) / 60.0
    feet = line["byram_coefficient"] * intensity ** line["byram_exponent"] / 0.3048
    assert feet == pytest.approx(ANDERSON_1982_FLAME_FT[key], rel=0.15), f"{key}: {feet:.1f} ft"


def test_flames_are_longer_at_the_head_than_on_the_flank():
    """A cell's intensity uses the speed of ITS part of the front: with only the downwind neighbour left to burn it is
    a head cell, with only the upwind neighbour left it is a backing cell."""

    def flame(open_side: int) -> float:
        grid, _ = make_fire(
            size=64, wind_mps=8.0, overrides=LONG_BURN
        )  # wind from the west (270°) pushes east
        grid.flaming_heat = np.full(grid.state.shape, 10_000.0, dtype=np.float32)
        grid.state[:] = CellState.BURNED
        grid.state[32, 32] = CellState.BURNING
        grid.state[32, 32 + open_side] = CellState.UNBURNED
        return float(grid.flame_length_m()[32, 32])

    head, backing = flame(+1), flame(-1)
    assert head > 2.0 * backing > 0.0, (head, backing)


def test_no_direct_attack_above_the_flame_limit():
    """Flames of 2.4 m or more cannot be sprayed; just below the limit they can."""
    limit = CREW["direct_attack_max_flame_m"]
    target = (ROAD_ROW + 3, COL)
    for flame, sprayed in ((limit, False), (limit - 0.1, True)):
        engine, ctx = _parked_engine([target])
        ctx._flame_length = np.zeros(ctx.fire.state.shape, dtype=np.float32)
        ctx._flame_length[target] = flame
        cell, _ = engine._hose_pick(ctx, target)
        assert (cell == target) is sprayed, (flame, cell)


def test_stand_off_follows_the_flames():
    """max(1 cell, 4 × the longest flame within 3 cells), rounded up to whole cells."""
    engine, ctx = _parked_engine([(ROAD_ROW + 3, COL)])
    cfg = CREW["standoff"]
    ctx._flame_length = np.zeros(ctx.fire.state.shape, dtype=np.float32)
    ctx._flame_length[ROAD_ROW + 3, COL] = 10.0  # 4 × 10 m = 40 m → 2 cells
    need = ctx.standoff_cells(cfg)
    assert need[ROAD_ROW, COL] == 2  # 3 cells away: inside the window
    assert need[ROAD_ROW - 1, COL] == cfg["min_cells"]  # 4 cells away: the flame is not "nearby"


def test_a_truck_may_work_next_to_a_short_flank():
    """A short flame needs only the 1-cell stand-off, so the truck may park on the next cell."""
    engine, ctx = _parked_engine([(ROAD_ROW + 1, COL)])
    assert ctx.fire_gap()[ROAD_ROW, COL] == 1
    assert not engine._truck_too_close(ctx)


def test_no_hose_lay_away_from_the_truck_in_strong_wind():
    """At or above the wind limit the crew stays at the truck: a cell needing a hose lay gets no nozzle."""
    target, truck = (ROAD_ROW + 3, COL), (ROAD_ROW, COL)
    engine, ctx = _parked_engine([target])
    ctx.wind_speed_mps = CREW["roadside_only_wind_mps"] - 0.1
    assert engine._nozzle_for(ctx, truck, target) is not None
    ctx.wind_speed_mps = CREW["roadside_only_wind_mps"]
    assert engine._nozzle_for(ctx, truck, target) is None
    assert engine._nozzle_for(ctx, truck, (ROAD_ROW + 1, COL)) == truck  # next to the truck is still roadside


def _road_ctx(first_col: int, last_col: int, burning: list[tuple[int, int]]):
    """A flat grass map with a road along row 20 between two columns and the given cells alight."""
    grid, _ = make_fire(size=128, overrides=LONG_BURN)
    rows, cols = zip(*burning, strict=True)
    grid.ignite(np.array(rows), np.array(cols))
    ctx = make_ctx(grid)
    road = np.zeros((128, 128), dtype=np.int8)
    road[ROAD_ROW, first_col : last_col + 1] = MINOR
    ctx.roads = RoadGraph(road, UNITS["roads"]["speed_kmh"])
    ctx.walk_router = GroundRouter(np.zeros((128, 128)), np.full((128, 128), 30), CREW["walking"])
    return ctx


def test_road_with_fire_at_both_ends_has_no_way_out():
    """Between two burning road cells nothing is clear of the fire, so no way out; on a long road there is one."""
    closed = _road_ctx(40, 48, [(ROAD_ROW, 40), (ROAD_ROW, 48)])
    assert not closed.road_escape(CREW["retreat_clearance_cells"], CREW["retreat_arrival_min"])[ROAD_ROW, 44]
    open_road = _road_ctx(0, 127, [(ROAD_ROW, 40)])
    assert open_road.road_escape(CREW["retreat_clearance_cells"], CREW["retreat_arrival_min"])[ROAD_ROW, 44]


def _hand_crew(burning: list[tuple[int, int]], sector_cell: tuple[int, int]):
    ctx = _road_ctx(0, 127, burning)
    ctx.engine_water_points_xy = np.array([cell_center(ROAD_ROW, 5)])
    crew = HandCrew(
        7, 1, UNITS["handcrew"], 0.0, cell_center(ROAD_ROW, 40), UNITS["roads"]["offmap_speed_kmh"]
    )
    crew.set_order(sector_of_cell(*sector_cell, 128), HandCrewMode.LINE)
    return crew, ctx


def test_hand_crew_rides_the_road_walks_in_and_cuts_line():
    """The transport stays on the road, the crew gets off and cuts a firebreak, and it has no water to spray."""
    crew, ctx = _hand_crew([(44, 56)], (30, 56))
    assert crew.water_L == 0
    on_foot = False
    # ride + walk in (~20 min), then one 30 m cell at the crew's line rate (D148: per person × size, ~53 min)
    cut_min = int(np.ceil(CELL_SIZE_M / crew.line_rate(str(ctx.fuel_category[44, 56]))))
    for _ in range(25 + cut_min):
        run_minutes([crew], ctx, 1)
        assert cell_of(crew.x, crew.y, 128)[0] == ROAD_ROW, "the transport left the road"
        on_foot = on_foot or crew.crew_on_foot
        if any(e["type"] == "firebreak" for e in ctx.events):
            break
    assert on_foot
    assert any(e["type"] == "firebreak" and e["unit"] == "handcrew_1" for e in ctx.events), crew.line_cells[
        :3
    ]
    assert not any(e["type"] == "spray" for e in ctx.events)


def test_hand_crews_stop_at_shorter_flames_than_engine_crews():
    """Flames of 1.8 m: an engine crew may work one cell away (limit 2.4 m), a hand crew may not (limit 1.2 m)."""
    assert UNITS["handcrew"]["direct_attack_max_flame_m"] == pytest.approx(1.2)
    burning = (ROAD_ROW + 5, COL)
    beside = (ROAD_ROW + 4, COL)
    crew, ctx = _hand_crew([burning], burning)
    engine, _ = _parked_engine([burning])
    ctx._flame_length = np.zeros(ctx.fire.state.shape, dtype=np.float32)
    ctx._flame_length[burning] = 1.8
    assert crew._next_to_hot(ctx, beside)
    assert not engine._next_to_hot(ctx, beside)


def test_hand_crew_reason_uses_its_own_order_names():
    """Its RETREAT is mode 1, which means ATTACK for an engine: the reason code must not say so."""
    crew, ctx = _hand_crew([(44, 56)], (30, 56))
    crew.set_order(0, HandCrewMode.RETREAT)
    assert crew._mode_name() == "retreat" and not crew._on_hose()
    assert int(HandCrewMode.RETREAT) == int(CrewMode.ATTACK)  # why the check above matters


def test_default_fleet_has_three_hand_crews():
    units = load_config()["units"]
    assert units["fleet"] == {"heli": 3, "engine": 4, "handcrew": 3, "drone": 3}
    assert units["fleet_override"] == "3,4,3,3"


def _engine_on_road(ctx, col: int):
    return Engine(3, 1, CREW, 0.0, cell_center(ROAD_ROW, col), UNITS["roads"]["offmap_speed_kmh"])


def test_crew_leaves_a_truck_with_no_road_out():
    """Fire on the road at both sides, close, nothing burned yet to shelter in: the crew gets off and walks. People first."""
    ctx = _road_ctx(40, 48, [(ROAD_ROW, 42), (ROAD_ROW, 46)])
    engine = _engine_on_road(ctx, 44)
    engine.set_order(0, CrewMode.ATTACK)
    run_minutes([engine], ctx, 1)
    assert engine.no_way_out and engine.crew_on_foot and engine.left_truck


def test_a_truck_does_not_drive_away_from_its_crew():
    """The "nearest safe road cell" may be farther from the crew than the truck is: then the truck stays."""
    ctx = _road_ctx(0, 127, [(ROAD_ROW + 30, 90)])
    engine = _engine_on_road(ctx, 44)
    engine.crew_on_foot, engine.crew_x, engine.crew_y = True, *cell_center(ROAD_ROW + 2, 44)
    engine._park_near = lambda *args, **kwargs: (ROAD_ROW, 90)
    engine.start_minute()
    engine._drive_to_crew(ctx, 1.0)
    assert (engine.x, engine.y) == cell_center(ROAD_ROW, 44)


def test_road_pieces_split_where_a_cell_is_closed():
    ctx = _road_ctx(0, 127, [(ROAD_ROW + 30, 90)])
    closed = np.zeros((128, 128), dtype=bool)
    assert ctx.roads.open_pieces(closed)[ROAD_ROW, 10] == ctx.roads.open_pieces(closed)[ROAD_ROW, 100]
    closed[ROAD_ROW, 50] = True
    pieces = ctx.roads.open_pieces(closed)
    assert pieces[ROAD_ROW, 10] != pieces[ROAD_ROW, 100]


def test_direction_table_gives_the_best_matching_direction():
    """Each neighbour offset maps to its own direction, and a long offset to the one with the largest cosine."""
    grid, _ = make_fire(size=32)
    reach = 32
    table = grid.direction_table(reach)
    for k, (dr, dc) in enumerate(zip(grid.dr, grid.dc, strict=True)):
        assert table[reach + dr, reach + dc] == k
    best = np.argmax((5.0 * grid.dr + 11.0 * grid.dc) / np.hypot(grid.dr, grid.dc))
    assert table[reach + 5, reach + 11] == best


def test_crew_keeps_its_nozzle_unless_a_new_cell_is_clearly_better():
    """D187 hysteresis: the crew is laying hose to pre-wet the target T. A burning cell B appears in reach, 4 cells from
    T (direct attack first would move the hose to a new nozzle by B). The crew keeps T and its nozzle while T is still
    unburned and the nozzle safe; once T is wet (sprayed) it moves on to B."""
    target, burning = (ROAD_ROW + 2, COL + 2), (ROAD_ROW + 3, COL - 2)
    engine, ctx = _parked_engine([burning])
    truck = (ROAD_ROW, COL)
    nozzle = engine._nozzle_for(ctx, truck, target)
    assert nozzle is not None
    fresh_cell, fresh_nozzle = engine._hose_choice(ctx, target)
    assert fresh_cell == burning and fresh_nozzle != nozzle  # without hysteresis: a new nozzle for B
    engine.crew_on_foot, engine.nozzle, engine._hose_cell = True, nozzle, target
    assert engine._hose_keep(ctx)
    assert engine._hose_pick(ctx, target) == (target, nozzle)  # B is not 2 cells nearer T than T itself
    ctx.fire.apply_water(*target)  # T sprayed: WET, no longer worth pre-wetting
    assert engine._hose_pick(ctx, target) == (fresh_cell, fresh_nozzle)


# ------------------------------------------------------------------ G3 (D150): indirect work when direct is barred
def _barred_engine():
    """Parked engine, strong wind (roadside only), a burning cell 4 rows away (no direct attack from the truck)."""
    engine, ctx = _parked_engine([(ROAD_ROW + 4, COL)])
    ctx.wind_speed_mps = CREW["roadside_only_wind_mps"]
    ctx.arrival_min = np.full(ctx.fire.state.shape, np.inf)
    return engine, ctx


def test_barred_engine_wets_a_line_beside_the_road():
    """The fire reaches the cell beside the truck in 30 min (< 60 min fully wet): the crew wets it from the truck."""
    engine, ctx = _barred_engine()
    truck, beside = (ROAD_ROW, COL), (ROAD_ROW + 1, COL)
    ctx.arrival_min[beside] = 30.0
    assert engine._hose_pick(ctx, (ROAD_ROW + 4, COL)) == (beside, truck)
    engine.cfg = dict(engine.cfg, indirect_work={"enabled": False, "margin_min": 20})
    assert engine._hose_pick(ctx, (ROAD_ROW + 4, COL)) == (None, None)  # before G3: nothing to do, it waits


def test_barred_engine_cuts_line_beside_the_road_when_no_cell_needs_water():
    """No cell in reach is due within the wet time: cut the cell beside the truck the fire reaches soonest, but only
    if the cut (30 m at the crew's rate) + margin fits before the fire."""
    engine, ctx = _barred_engine()
    need = (
        30.0 / engine.line_rate(str(ctx.fuel_category[ROAD_ROW + 1, COL]))
        + CREW["indirect_work"]["margin_min"]
    )
    ctx.arrival_min[ROAD_ROW + 1, COL] = need - 1.0  # too soon to finish
    ctx.arrival_min[ROAD_ROW + 1, COL + 1] = need + 10.0
    ctx.arrival_min[ROAD_ROW - 1, COL] = need + 50.0
    assert engine._wet_line_cells(ctx, (ROAD_ROW, COL)) == []
    assert engine._roadside_cut_cell(ctx, (ROAD_ROW, COL)) == (ROAD_ROW + 1, COL + 1)


# ------------------------------------------------------------------ G4 (D151): crew safety
def test_a_crew_at_its_station_leaves_early_when_the_fire_comes_close():
    """Still in its alarm delay + turnout: a fire within `station_alarm.cells` of the station is seen there, the crew
    leaves after `station_alarm.turnout_min`; a fire farther away changes nothing."""
    alarm = CREW["station_alarm"]
    engine, ctx = _parked_engine([(ROAD_ROW + alarm["cells"], COL)])
    engine.arrive_min = 40.0
    engine._station_alarm(ctx)
    assert engine.arrive_min == ctx.t_min + alarm["turnout_min"]
    engine, ctx = _parked_engine([(ROAD_ROW + alarm["cells"] + 2, COL)])
    engine.arrive_min = 40.0
    engine._station_alarm(ctx)
    assert engine.arrive_min == 40.0


def test_ember_zone_is_downwind_of_burning_cells_in_strong_wind():
    """Wind from the west (270°) at the ember wind: cells a few cells EAST of a burning cell are in the ember zone, the
    same distance west (upwind) or far off the axis is not; below the ember wind there is no zone."""
    fire_cell = (ROAD_ROW + 6, COL)
    engine, ctx = _parked_engine([fire_cell])
    ctx.wind_from_deg, ctx.wind_speed_mps = 270.0, CREW["ember_safety"]["wind_mps"]
    assert engine._ember_zone(ctx, (fire_cell[0], COL + 3))
    assert not engine._ember_zone(ctx, (fire_cell[0], COL - 3))
    assert not engine._ember_zone(ctx, (fire_cell[0] + 5, COL + 3))  # 5 cells off the downwind axis
    ctx.wind_speed_mps = CREW["ember_safety"]["wind_mps"] - 0.5
    assert not engine._ember_zone(ctx, (fire_cell[0], COL + 3))


def test_sampled_ignitions_keep_away_from_their_station():
    """Training sampler (Step 5): no ignition within `scenario.ignition_free_station_m` of its station."""
    from src.env.scenario import sample_scenario
    from src.mapprep.catalog import load_tiles

    cfg = load_config()
    tiles = load_tiles("train", cfg)
    rng = np.random.default_rng(0)
    for _ in range(40):
        scenario, _ = sample_scenario(rng, cfg, tiles)
        r, c = scenario.ignitions[0]
        x, y = cell_center(r, c)
        gap = float(np.hypot(scenario.station_xy[0] - x, scenario.station_xy[1] - y))
        assert gap >= cfg["scenario"]["ignition_free_station_m"] - 30.0, gap  # cell-centre rounding


# ------------------------------------------------------------------ D153: strong-wind doctrine (stand-down)
def test_stand_down_zone_near_the_fire_in_strong_wind():
    """At `strong_wind.wind_mps` cells within `fire_cells` of the flames are closed to people on foot; one cell
    farther, or in lighter wind, they are not."""
    sw = CREW["strong_wind"]
    fire_cell = (ROAD_ROW + 10, COL)
    engine, ctx = _parked_engine([fire_cell])
    ctx.wind_speed_mps = sw["wind_mps"]
    assert engine._stood_down(ctx, (fire_cell[0] - sw["fire_cells"], COL))
    assert not engine._stood_down(ctx, (fire_cell[0] - sw["fire_cells"] - 1, COL))
    ctx.wind_speed_mps = sw["wind_mps"] - 0.1
    assert not engine._stood_down(ctx, (fire_cell[0] - sw["fire_cells"], COL))
    assert UNITS["handcrew"]["strong_wind"] == sw  # hand crews follow the same doctrine


def test_no_roadside_cut_in_the_stand_down_zone():
    """The G3 roadside cut beside the truck is work on foot: barred within the zone in strong wind (wet line only)."""
    engine, ctx = _barred_engine()  # fire 4 rows from the truck
    need = (
        30.0 / engine.line_rate(str(ctx.fuel_category[ROAD_ROW + 1, COL]))
        + CREW["indirect_work"]["margin_min"]
    )
    ctx.arrival_min[ROAD_ROW + 1, COL] = need + 10.0
    ctx.wind_speed_mps = CREW["strong_wind"]["wind_mps"] - 0.1
    assert engine._roadside_cut_cell(ctx, (ROAD_ROW, COL)) == (ROAD_ROW + 1, COL)
    ctx.wind_speed_mps = CREW["strong_wind"]["wind_mps"]
    assert engine._roadside_cut_cell(ctx, (ROAD_ROW, COL)) is None


def test_a_crew_on_foot_away_from_its_truck_leaves_the_stand_down_zone():
    """Crew on foot 3 cells from its truck, 4 cells from the fire (slow grass, nothing due soon): in light wind it
    keeps working; in strong wind it goes back to the truck."""
    fire_cell = (ROAD_ROW + 7, COL)
    for wind, retreats in (
        (CREW["strong_wind"]["wind_mps"] - 1.0, False),
        (CREW["strong_wind"]["wind_mps"], True),
    ):
        engine, ctx = _parked_engine([fire_cell])
        ctx.wind_speed_mps, ctx.wind_from_deg = (
            wind,
            0.0,
        )  # from the north: embers go south, away from the crew
        ctx.arrival_min = np.full(ctx.fire.state.shape, np.inf)
        engine.crew_on_foot, (engine.crew_x, engine.crew_y) = True, cell_center(ROAD_ROW + 3, COL)
        engine._local_arrival = lambda ctx: np.full(ctx.fire.state.shape, np.inf)  # nothing due soon
        engine.start_minute()
        assert engine._crew_safety(ctx, 1.0) is retreats, wind


# ------------------------------------------------------------------ D154: no back-and-forth on foot
def test_a_retreat_to_a_safe_truck_ends_at_the_truck():
    """Once a crew on foot retreats towards a safe truck it keeps going, even when the fire is no longer due soon
    (before: it turned back the next minute, then retreated again: one-minute dithering)."""
    engine, ctx = _parked_engine([(ROAD_ROW + 30, COL)])  # fire far away: not soon, beyond the clearance
    ctx.arrival_min = np.full(ctx.fire.state.shape, np.inf)
    engine.crew_on_foot, (engine.crew_x, engine.crew_y) = True, cell_center(ROAD_ROW + 4, COL)
    engine.retreating = True
    engine.start_minute()
    before = float(np.hypot(engine.crew_x - engine.x, engine.crew_y - engine.y))
    assert engine._crew_safety(ctx, 1.0)
    assert engine.retreating
    assert float(np.hypot(engine.crew_x - engine.x, engine.crew_y - engine.y)) < before


def test_a_line_walk_keeps_out_of_the_safety_radius():
    """The walk out to a line cell is planned clear of the safety radius (where the crew would at once turn back):
    behind a burning cell the route goes round it at more than `safety_radius_cells`."""
    burning = (ROAD_ROW + 4, COL)
    engine, ctx = _parked_engine([burning])
    engine.crew_on_foot, (engine.crew_x, engine.crew_y) = True, cell_center(ROAD_ROW, COL)
    engine._walk(ctx, *cell_center(ROAD_ROW + 8, COL), 0.0, clear=True)
    assert engine.walk_reaches and engine.walk_kind == "clear"
    gap = ctx.fire_gap()
    assert all(gap[ctx.walk_router.cell_of(*w)] > CREW["safety_radius_cells"] for w in engine.walk_wps[:-1])


def test_road_path_check_needs_one_road_piece_from_station_to_fire():
    """Step 5 (D155): a road from the station that ends within 1 km of the ignition passes; one that stops 1.5 km
    short (and a separate road piece near the fire) does not; a tile without roads is not checked."""
    from types import SimpleNamespace

    from src.env.scenario import road_path_ok

    cfg = load_config()
    max_m = cfg["scenario"]["road_path_check"]["max_m"]
    station, fire = (10, 10), (10, 100)
    road = np.zeros((128, 128), dtype=np.int8)
    road[10, 10:70] = MINOR  # ends 30 cells (900 m) before the fire
    assert road_path_ok(SimpleNamespace(tile_id="t_near", road_class=road), station, fire, max_m, cfg)
    road = np.zeros((128, 128), dtype=np.int8)
    road[10, 10:50] = MINOR  # ends 50 cells (1.5 km) short
    road[10, 60:110] = MINOR  # another piece past the fire, 10 cells of gap: not joined
    assert not road_path_ok(SimpleNamespace(tile_id="t_far", road_class=road), station, fire, max_m, cfg)
    assert road_path_ok(SimpleNamespace(tile_id="t_none", road_class=None), station, fire, max_m, cfg) is None
