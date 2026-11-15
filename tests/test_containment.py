"""Control tests (Batch 1 Step 4, BATCH1_SIM_FIX.md): water and lines hold the fire, and the fire never spreads where it
cannot. Fire-only grids (tests/fire_helpers.py) with ROS noise off and spotting off unless the test is about them; the env
for the two tests that need units. Numbers are printed (pytest -s) so the report can quote them."""

import numpy as np
import pytest

from src.contract import CELL_SIZE_M, CellState
from tests.fire_helpers import make_fire, run

QUIET = {"fire": {"spotting": {"enabled": False}, "spread": {"ros_noise_sigma": 0.0}}}
LIT = (CellState.BURNING, CellState.BURNED)


def _affected(grid) -> int:
    return int(np.isin(grid.state, LIT).sum())


# ------------------------------------------------------------------ 1. put-out holds
def test_putting_out_every_burning_cell_ends_the_fire_for_good():
    """A small fire after 20 min, every burning cell put out: the fire is out and the burned area never changes in 6 h."""
    grid, _ = make_fire(size=48, fuel_key="FM1", wind_mps=5.0, wind_from_deg=270.0, overrides=QUIET)
    grid.ignite(np.array([24]), np.array([12]))
    run(grid, 20)
    rows, cols = np.nonzero(grid.state == CellState.BURNING)
    assert rows.size > 5, "the test needs a fire with a front"
    for r, c in zip(rows, cols, strict=True):
        assert grid.apply_water(int(r), int(c))
    before = _affected(grid)
    assert grid.is_out()
    for minute in range(360):
        grid.step(1.0)
        assert grid.is_out(), f"burning again at minute {minute}"
    assert _affected(grid) == before
    print(f"\n[put-out holds] {rows.size} cells put out, burned area {before} cells, unchanged for 360 min")


# ------------------------------------------------------------------ 2. no reignition
def test_put_out_cells_never_burn_again_over_50_seeded_fires():
    """50 seeded fires (spotting ON, ROS noise ON, 3 fuels, wind 0–12 m/s): water puts out random burning cells every
    5 min; no put-out cell is ever BURNING again."""
    fuels = ["FM1", "FM4", "FM10"]
    rechecked = 0
    for seed in range(50):
        rng = np.random.default_rng(seed)
        grid, _ = make_fire(size=40, fuel_key=fuels[seed % 3], moisture_class=1, wind_mps=float(seed % 13),
                            wind_from_deg=float(rng.uniform(0, 360)), seed=seed)  # fmt: skip
        grid.ignite(np.array([20]), np.array([20]))
        out = np.zeros_like(grid.state, dtype=bool)
        for minute in range(120):
            if minute % 5 == 4:
                rows, cols = np.nonzero(grid.state == CellState.BURNING)
                for i in rng.choice(rows.size, size=min(3, rows.size), replace=False) if rows.size else []:
                    if grid.apply_water(int(rows[i]), int(cols[i])):
                        out[rows[i], cols[i]] = True
            grid.step(1.0)
            assert not (out & (grid.state == CellState.BURNING)).any(), (
                f"seed {seed}: a put-out cell burns again"
            )
        rechecked += int(out.sum())
    assert rechecked > 500
    print(f"\n[no reignition] 50 fires, {rechecked} put-out cells, 0 burned again")


# ------------------------------------------------------------------ 3. wet band delays
def expected_wet_band_hold_min(
    duration_min: float, fade_fraction: float, n_cells: int, ros_m_per_min: float
) -> float:
    """How long a band of `n_cells` wet cells holds a head fire of speed R (D135 fade; the addendum to the gate review).

    - fully wet for T_full = k (1 − f) minutes: nothing spreads in;
    - then over the fade time F = k f the spread into a wet cell grows linearly, fade(s) = s / F, so a cell's
      ignition progress after s minutes of fade is ∫ (u / F) R / d du = R s² / (2 F d) and it lights at
      s₁ = √(2 F d / R); the i-th band cell lights at s_i = √(i · 2 F d / R) (each starts from the cell before it,
      the fade keeps growing: (s_i² − s_{i−1}²) R / (2 F d) = 1);
    - the first dry cell behind the band then needs d / R.
    held = T_full + √(2 n F d / R) + d / R   (valid while √(2 n F d / R) ≤ F, i.e. the band burns through during the fade)
    """
    full, fade = duration_min * (1.0 - fade_fraction), duration_min * fade_fraction
    through = np.sqrt(2.0 * n_cells * fade * CELL_SIZE_M / ros_m_per_min)
    assert through <= fade, "the band outlasts the fade: the formula does not apply"
    return full + through + CELL_SIZE_M / ros_m_per_min


def _wet_band_run(fuel_key: str):
    """A 3-cell wet band (full water) across a head fire, dropped when the front is 2 cells away (columns 30–32).
    Returns (held minutes or None if the head never crossed, head speed m/min, wet config, fire out on the near side)."""
    grid, cfg = make_fire(size=60, fuel_key=fuel_key, moisture_class=1, wind_mps=5.0, wind_from_deg=270.0,
                          overrides=QUIET)  # fmt: skip
    wet = cfg["fire"]["wet"]
    grid.ignite(np.arange(5, 55), np.full(50, 3))
    t, dropped, reached = 0, None, {}
    while dropped is None and t < 600:
        grid.step(1.0)
        t += 1
        for col in (13, 23):
            if col not in reached and np.isin(grid.state[:, col], LIT).any():
                reached[col] = t
        if np.isin(grid.state[:, 28], LIT).any():  # front 2 cells before the band (columns 30–32)
            for r in range(60):
                for c in (30, 31, 32):
                    grid.apply_water(r, c)
            dropped = t
    assert dropped is not None
    ros = 10 * CELL_SIZE_M / (reached[23] - reached[13])  # head speed, m/min
    crossed = None
    while t < dropped + 3 * wet["duration_min"]:
        grid.step(1.0)
        t += 1
        if np.isin(grid.state[:, 33:], LIT).any():
            crossed = t
            break
    return (None if crossed is None else crossed - dropped), ros, wet, grid.is_out()


@pytest.mark.parametrize("fuel_key", ["FM1", "FM4"])
def test_wet_band_holds_a_grass_or_shrub_head_fire(fuel_key):
    """D183: grass (10 min) and shrub (30 min) cannot smoulder past their flaming time long enough to outlast a full
    90 min wetting, so the sources next to the band burn out and the band HOLDS: nothing beyond it burns in 3 × the wet
    time, and the fire is out."""
    held, ros, wet, out = _wet_band_run(fuel_key)
    print(f"\n[wet band] {fuel_key}: head {ros:.1f} m/min, wet {wet['duration_min']} min: "
          f"{'held for good' if held is None else f'crossed after {held} min'}, fire out {out}")  # fmt: skip
    assert held is None, f"{fuel_key}: the head crossed the wet band after {held} min"
    assert out, f"{fuel_key}: the fire is still burning next to the band"


def test_wet_band_only_delays_a_forest_head_fire_as_the_fade_predicts():
    """D183: forest may smoulder 60 min past its flaming time, enough to wait for the band's fade, so the band only
    DELAYS a forest head fire. The forest head (≈ 2 m/min here) is too slow to cross the band during the fade, so the
    exact formula (`expected_wet_band_hold_min`, valid only when the band burns through during the fade) does not apply;
    the delay is bounded instead: at least the fully wet time + one cell at the head speed (nothing enters a fully wet
    cell), at most the whole wet time + the band and the next cell at the full head speed (dry cells, ± 3 min steps)."""
    held, ros, wet, _ = _wet_band_run("FM10")
    assert held is not None, "forest: the band held for good, it should only delay a forest fire"
    k, f, d = wet["duration_min"], wet["fade_fraction"], CELL_SIZE_M
    low, high = k * (1.0 - f) + d / ros, k + 4 * d / ros + 3.0
    print(f"\n[wet band] FM10: wet {k} min, fade {f:.3f}, head {ros:.1f} m/min: held {held} min, "
          f"bounds {low:.0f}–{high:.0f} min")  # fmt: skip
    assert low <= held <= high, f"held {held} min, expected {low:.0f}–{high:.0f} min"


def test_wet_band_formula_holds_when_the_band_burns_through_during_the_fade():
    """The fade formula itself (D135), where it applies: a grass head fire with the smoulder rule of the D135 test (flat
    120 min, `smoulder_min` not given), so the sources wait for the band and the head crosses it during the fade."""
    grid, cfg = make_fire(size=60, fuel_key="FM1", moisture_class=1, wind_mps=5.0, wind_from_deg=270.0,
                          overrides=QUIET, wet_smoulder_by_fuel=False)  # fmt: skip
    wet = cfg["fire"]["wet"]
    grid.ignite(np.arange(5, 55), np.full(50, 3))
    t, dropped, reached = 0, None, {}
    while dropped is None and t < 600:
        grid.step(1.0)
        t += 1
        for col in (13, 23):
            if col not in reached and np.isin(grid.state[:, col], LIT).any():
                reached[col] = t
        if np.isin(grid.state[:, 28], LIT).any():
            for r in range(60):
                for c in (30, 31, 32):
                    grid.apply_water(r, c)
            dropped = t
    ros = 10 * CELL_SIZE_M / (reached[23] - reached[13])
    crossed = None
    while t < dropped + 3 * wet["duration_min"]:
        grid.step(1.0)
        t += 1
        if np.isin(grid.state[:, 33:], LIT).any():
            crossed = t
            break
    assert crossed is not None
    expected = expected_wet_band_hold_min(wet["duration_min"], wet["fade_fraction"], 3, ros)
    assert abs((crossed - dropped) - expected) <= 3.0, (
        f"held {crossed - dropped} min, formula {expected:.1f} min"
    )


# ------------------------------------------------------------------ 4. line holds
def _ring_fire(seed: int, spotting: bool):
    overrides = {"fire": {"spotting": {"enabled": spotting}}}
    grid, _ = make_fire(size=60, fuel_key="FM4", moisture_class=0, wind_mps=10.0, wind_from_deg=270.0, seed=seed,
                        overrides=overrides)  # fmt: skip
    rows, cols = np.mgrid[0:60, 0:60]
    ring = np.maximum(np.abs(rows - 30), np.abs(cols - 30)) == 10  # a square LINE 10 cells from the ignition
    for r, c in zip(*np.nonzero(ring), strict=True):
        grid.make_firebreak(int(r), int(c))
    grid.ignite(np.array([30]), np.array([30]))
    inside = np.maximum(np.abs(rows - 30), np.abs(cols - 30)) < 10
    run(grid, 360)
    return grid, inside


def test_a_complete_line_ring_holds_without_spotting():
    """A complete 1-cell LINE ring around a shrub fire in 10 m/s wind, no spotting: nothing outside burns in 6 h."""
    grid, inside = _ring_fire(seed=0, spotting=False)
    outside_lit = int((np.isin(grid.state, LIT) & ~inside).sum())
    assert outside_lit == 0
    # Not asserted: that the fire is out. Backing against 10 m/s is slow; after 6 h it still creeps upwind inside the ring.
    burning = int((grid.state == CellState.BURNING).sum())
    print(
        f"\n[line holds] no spotting: {int(np.isin(grid.state, LIT).sum())} cells lit, all inside; {burning} still burning"
    )


def test_line_ring_with_spotting_escape_rate_is_reported():
    """Same ring with spotting ON (shrub embers 2–5 cells at 10 m/s): report how often the fire gets out. Expected
    small but not zero (BATCH1_SIM_FIX.md Step 4.4): embers can cross a 30 m line, as in real fires."""
    escaped = 0
    for seed in range(20):
        grid, inside = _ring_fire(seed=seed, spotting=True)
        escaped += int((np.isin(grid.state, LIT) & ~inside).any())
    print(f"\n[line holds] spotting on: escaped the ring in {escaped} of 20 seeds")
    assert escaped < 20, "with spotting a ring should still hold some fires"


# ------------------------------------------------------------------ 6. no hidden spread
def _check_step(
    before: np.ndarray, after: np.ndarray, spot_cells: np.ndarray, dr: np.ndarray, dc: np.ndarray
) -> int:
    """New BURNING cells must chain back (within one minute's sub-steps) to a cell that burned before, or an ember."""
    h, w = before.shape
    new = (after == CellState.BURNING) & (before != CellState.BURNING) & (before != CellState.BURNED)
    allowed = before == CellState.BURNING
    allowed.ravel()[spot_cells] = True
    ok = new & allowed
    while True:
        grown = np.zeros_like(allowed)
        for k in range(dr.size):
            src = np.roll(
                np.roll(allowed, dr[k], axis=0), dc[k], axis=1
            )  # cell + (dr, dc) receives from cell
            if dr[k] > 0:
                src[: dr[k], :] = False
            elif dr[k] < 0:
                src[dr[k] :, :] = False
            if dc[k] > 0:
                src[:, : dc[k]] = False
            elif dc[k] < 0:
                src[:, dc[k] :] = False
            grown |= src
        add = new & grown & ~ok
        if not add.any():
            break
        ok |= add
        allowed |= add
    bad = int((new & ~ok).sum())
    assert h and w
    return bad


@pytest.mark.slow
def test_no_hidden_spread_in_20_episodes():
    """20 env episodes (val scenarios, nearest-flames so water and lines are in play, first 2 h): every cell that becomes
    BURNING in a minute has a burning neighbour within the spread stencil (16 directions) before that minute, through a
    chain of cells lit in the same minute's sub-steps, or was lit by an ember."""
    from src.config import load_config
    from src.env.wildfire_env import WildfireEnv
    from src.eval.run_set import load_set
    from src.mapprep.catalog import MAPS_DIR, tile_split
    from src.mapprep.tilemap import TileMap
    from src.policies import get_policy

    cfg = load_config()
    envs: dict = {}
    checked = bad = 0
    for spec in load_set("val")[:20]:
        split = tile_split(TileMap.load(MAPS_DIR / spec["tile"]), cfg)
        env = envs.setdefault(split, WildfireEnv(split=split, map_source="tiles"))
        obs, _ = env.reset(seed=spec["sim_seed"], options={"spec": spec})
        fire_step = env.fire.step

        def checked_step(dt_min: float = 1.0, fire=env.fire, step=fire_step):
            nonlocal checked, bad
            before = fire.state.copy()
            result = step(dt_min)
            bad += _check_step(before, fire.state, result.spot_cells, fire.dr, fire.dc)
            checked += 1
            return result

        env.fire.step = checked_step
        rng = np.random.default_rng(spec["sim_seed"])
        for _ in range(24):
            obs, _, term, trunc, _ = env.step(get_policy("nearest")(obs, env.action_masks(), env.fleet, rng))
            if term or trunc:
                break
    print(f"\n[no hidden spread] {checked} physics minutes in 20 episodes, {bad} cells lit without a source")
    assert bad == 0


# ------------------------------------------------------------------ gate: which scenarios are "medium"
def test_medium_scenarios_are_the_middle_by_do_nothing_difficulty():
    """Fires that go out alone are left out; an escape ranks above any non-escape (earlier = harder); else burned ha."""
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from scripts.controllability_gate import medium_scenarios

    def row(name, ha, escaped=False, minutes=360, out=False, policy="do_nothing"):
        return {"policy": policy, "scenario": name, "burned_ha": ha, "escaped": escaped, "minutes": minutes,
                "fire_out": out}  # fmt: skip

    rows = [row("out", 1, out=True), row("small", 5), row("mid", 50), row("big", 400),
            row("late_escape", 30, True, 300), row("early_escape", 10, True, 60),
            row("big", 0, policy="nearest")]  # fmt: skip
    # order without "out": small < mid < big < late_escape < early_escape → middle 3 = mid, big, late_escape
    assert medium_scenarios(rows, 3) == ["mid", "big", "late_escape"]
