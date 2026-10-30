"""Frozen evaluation sets and the geographic hold-out (FIX_BRIEF Phases 4–5, team decision Q4)."""

import math

import numpy as np
import pytest
import yaml

from src.baselines.simple import do_nothing
from src.config import ROOT, load_config
from src.env.scenario import MAPS_DIR, tile_split
from src.env.wildfire_env import WildfireEnv
from src.mapprep.tilemap import TileMap

SETS = {
    name: yaml.safe_load((ROOT / "configs" / f"{name}_set.yaml").read_text(encoding="utf-8"))
    for name in ("test", "val")
}


def _square(tile: TileMap) -> tuple[float, float, float]:
    """(x, y, half side) of a tile in UTM metres, from its saved affine transform."""
    a, _, c, _, e, f = tile.meta["transform"]
    half = tile.shape[0] * a / 2
    return c + half, f + tile.shape[0] * e / 2, half


def test_training_tiles_keep_3_km_away_from_test_and_validation_regions():
    """Geographic hold-out: no training tile (named or bank) comes within 3 km of a test / validation tile."""
    cfg = load_config()
    buffer_m = cfg["tile_bank"]["holdout_buffer_km"] * 1000
    tiles = [TileMap.load(d) for d in sorted(MAPS_DIR.iterdir()) if (d / "meta.json").exists()]
    held = [_square(t) for t in tiles if tile_split(t, cfg) in ("test", "val")]
    train = [t for t in tiles if tile_split(t, cfg) == "train"]
    assert len(held) == 3 and len(train) >= 2  # Damour + Ehden (test), Bentael (val); Chouf, Akkar, bank
    for t in train:
        x, y, h = _square(t)
        for hx, hy, hh in held:
            gap = math.hypot(max(0.0, abs(x - hx) - h - hh), max(0.0, abs(y - hy) - h - hh))
            assert gap >= buffer_m, f"{t.tile_id} is only {gap:.0f} m from a held-out tile"


def test_frozen_sets_have_the_agreed_composition():
    test, val = SETS["test"], SETS["val"]
    assert test["frozen"] and val["frozen"]
    s = test["scenarios"]
    assert len(s) == 60 and {e["tile"] for e in s} == {"damour_test", "horsh_ehden_test"}
    assert sum(len(e["ignitions"]) == 2 for e in s) == 20
    assert sum(e["wind_shift"] is not None for e in s) == 10
    assert sum(e["near_asset"] for e in s) == 30
    hours = [e["start_hour"] for e in s]
    assert (
        any(7 <= h < 16 for h in hours)
        and any(16 <= h < 19.5 for h in hours)
        and any(h >= 19.5 or h < 6 for h in hours)
    )
    v = val["scenarios"]
    assert len(v) == 60 and sum(e["tile"] == "bentael_01" for e in v) == 40
    assert {e["tile"] for e in v} - {"bentael_01"} <= {"chouf_01", "akkar_01"}
    assert len({e["id"] for e in s + v}) == 120


V1_WINDOW = {"scenario": {"window": {"cells": 128}}}  # the frozen v1 sets were cut for this window


def test_a_test_scenario_replays_exactly_and_train_envs_refuse_it():
    spec = next(e for e in SETS["test"]["scenarios"] if len(e["ignitions"]) == 2 and e["ignitions"][1][2] > 0)
    env = WildfireEnv(split="test", map_source="tiles", config_overrides=V1_WINDOW)
    env.reset(seed=spec["sim_seed"], options={"spec": spec})
    sc = env.scenario
    assert (sc.wind_speed_mps, sc.wind_from_deg, sc.moisture) == (
        spec["wind"]["speed"],
        spec["wind"]["dir_deg"],
        spec["moisture"],
    )
    assert sc.alarm_delay_min == spec["alarm_delay_min"] and sc.k_rot90 == 0 and not sc.flip
    (r1, c1), (r2, c2) = sc.ignitions
    t2 = spec["ignitions"][1][2]
    assert env.fire.state[r1, c1] == 1 and env.fire.state[r2, c2] == 0  # second fire not yet started
    for _ in range(math.ceil(t2 / 5)):
        env.step(do_nothing(None, env.action_masks(), env.fleet, None))  # stand down (13 slots, D102)
    assert env.fire.state[r2, c2] in (1, 2)  # it started at its minute
    with pytest.raises(ValueError):
        WildfireEnv(split="train", map_source="tiles", config_overrides=V1_WINDOW).reset(
            seed=0, options={"spec": spec}
        )


@pytest.mark.parametrize("which", ["test", "val"])
def test_every_frozen_scenario_fits_the_default_window(which):
    """Every v1 test and validation fire replays at the default window (192): the test tiles were rebuilt at 384²
    around the same centres (2026-10-25, D90; strict xfail until then), the validation tiles in Phase 2."""
    from src.config import load_config
    from src.env.scenario import scenario_from_spec

    cfg = load_config()
    for spec in SETS[which]["scenarios"]:
        _, window = scenario_from_spec(spec, cfg)  # raises ValueError if the window leaves the tile
        assert window.shape == (cfg["scenario"]["window"]["cells"],) * 2


def test_training_start_hours_follow_day_prob():
    """day_prob of training starts fall in day_hours, the rest at other hours (team 2026-10-15: 0.75 in 08–18;
    Phase 1b 2026-10-21: 1/3 in 07–16 to match the frozen sets)."""
    from src.env.scenario import sample_start_hour

    hour_cfg = load_config()["scenario"]["start_hour"]
    rng = np.random.default_rng(0)
    hours = np.array([sample_start_hour(rng, hour_cfg) for _ in range(4000)])
    lo, hi = hour_cfg["day_hours"]
    assert ((hours >= 0) & (hours < 24)).all()
    assert np.mean((hours >= lo) & (hours < hi)) == pytest.approx(hour_cfg["day_prob"], abs=0.03)
    assert (hours < 6).any() and (hours >= 20).any()  # night starts still happen


def test_training_mix_matches_the_validation_set():
    """Phase 1b (team 2026-10-21): training samples a second fire, a wind shift and night starts at about the frozen
    validation set's rates (0.32 / 0.18 / 52 % outside 06–18), and the second fire starts 0, 10 or 20 min later."""
    from src.env.scenario import load_tiles, sample_scenario

    cfg = load_config()
    tiles = load_tiles("train", cfg, "synthetic")
    rng = np.random.default_rng(1)
    scenarios = [sample_scenario(rng, cfg, tiles)[0] for _ in range(600)]
    two = np.mean([len(s.ignitions) == 2 for s in scenarios])
    shift = np.mean([s.wind_shift is not None for s in scenarios])
    night = np.mean([not (6.0 <= s.start_hour < 18.0) for s in scenarios])
    assert two == pytest.approx(cfg["scenario"]["ignition"]["second_fire_prob"], abs=0.05)
    assert shift == pytest.approx(cfg["scenario"]["wind"]["shift"]["prob"], abs=0.05)
    assert night == pytest.approx(31 / 60, abs=0.06)
    for s in scenarios:
        assert len(s.ignition_times) == len(s.ignitions) and s.ignition_times[0] == 0
        assert all(t in (0, 10, 20) for t in s.ignition_times)
        n, margin = cfg["scenario"]["window"]["cells"], cfg["scenario"]["ignition"]["border_margin_cells"]
        for r, c in s.ignitions[
            1:
        ]:  # contract v2: a second fire never starts next to the border (instant escape)
            assert min(r, c, n - 1 - r, n - 1 - c) >= margin
        if s.wind_shift is not None:
            lo, hi = cfg["scenario"]["wind"]["speed_mps"]
            assert lo <= s.wind_shift["new_speed_mps"] <= hi


def test_training_mix_draws_do_not_move_the_other_draws():
    """The new mix draws come from their own generator: with the mix switched off, the same seed gives the same
    scenario as with it on (apart from the second fire and the shift themselves)."""
    from src.env.scenario import load_tiles, sample_scenario

    on = load_config()
    off = load_config(
        {"scenario": {"ignition": {"second_fire_prob": 0.0}, "wind": {"shift": {"enabled": False}}}}
    )
    tiles = load_tiles("train", on, "synthetic")
    for seed in range(20):
        a, _ = sample_scenario(np.random.default_rng(seed), on, tiles)
        b, _ = sample_scenario(np.random.default_rng(seed), off, tiles)
        assert a.ignitions[0] == b.ignitions[0] and a.window_origin == b.window_origin
        assert (a.wind_speed_mps, a.wind_from_deg, a.moisture, a.start_hour) == (
            b.wind_speed_mps,
            b.wind_from_deg,
            b.moisture,
            b.start_hour,
        )
