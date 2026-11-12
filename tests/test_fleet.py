"""Unit types, 13 fixed slots, masks and the fleet per episode (SIM-V2 Phase 4c, D99/D100).

Main test of 4c (phase4_design.md §5): nvec and masks are correct for every fleet size, including a hand-picked
one, and absent slots never act.
"""

from __future__ import annotations

import itertools

import numpy as np
import pytest

from src import contract as C
from src.config import load_config
from src.contract import (
    FLEET_LAYOUT,
    MODES,
    N_SECTORS,
    N_SLOTS,
    NO_OP_MODE,
    VEC_GLOBAL_FIELDS,
    VEC_UNIT_FIELDS,
)
from src.env.fleet import fleet_label, parse_fleet, sample_fleet
from src.env.scenario import sample_scenario
from src.env.wildfire_env import WildfireEnv
from src.mapprep.catalog import load_tiles

SMALL = {"scenario": {"window": {"cells": 128}}}


def _split_mask(env: WildfireEnv) -> list[np.ndarray]:
    return np.split(env.action_masks(), np.cumsum(env.nvec)[:-1])


# ---------------------------------------------------------------- contract layout


def test_slot_layout_and_nvec():
    assert N_SLOTS == 13
    assert (
        FLEET_LAYOUT
        == [C.UnitType.HELI] * 3
        + [C.UnitType.ENGINE] * 4
        + [C.UnitType.HANDCREW] * 3
        + [C.UnitType.DRONE] * 3
    )
    assert C.ACTION_NVEC == [64, 3] * 3 + [64, 4] * 4 + [64, 3] * 3 + [64, 3] * 3
    assert sum(C.ACTION_NVEC) == 875
    assert C.UnitType.CREW is C.UnitType.ENGINE  # the v1 name is an alias
    assert C.fleet_slots({C.UnitType.HELI: 1, C.UnitType.HANDCREW: 2}) == [0, 7, 8]


def test_parse_fleet_forms_and_limits():
    want = {"heli": 2, "engine": 2, "handcrew": 0, "drone": 2}
    assert parse_fleet("2,2,0,2") == want
    assert parse_fleet({"heli": 2, "crew": 2, "drone": 2}) == want  # the frozen sets' v1 form
    assert parse_fleet(["heli", "heli", "crew", "crew", "drone", "drone"]) == want
    assert fleet_label(parse_fleet("3,4,3,3")) == "3,4,3,3"
    with pytest.raises(ValueError):
        parse_fleet("4,0,0,0")  # 3 helicopters at most (D99)
    with pytest.raises(ValueError):
        parse_fleet("1,1,1")


# ---------------------------------------------------------------- the main 4c test


def test_masks_for_every_fleet_size():
    """All 4·5·4·4 = 320 fleets: fixed nvec; present slots free; absent slots masked to sector 0 + no-op."""
    env = WildfireEnv(map_source="synthetic", config_overrides=SMALL)
    present_slot_counts = set()
    for counts in itertools.product(range(4), range(5), range(4), range(4)):
        env.fleet_override = parse_fleet(",".join(map(str, counts)))
        obs, info = env.reset(seed=sum(counts))
        assert list(env.action_space.nvec) == C.ACTION_NVEC and obs["vec"].shape == (C.vec_size(N_SLOTS),)
        assert info["fleet"] == ",".join(map(str, counts))
        parts = _split_mask(env)
        for slot, unit in enumerate(env.slot_units):
            sector, mode = parts[2 * slot], parts[2 * slot + 1]
            if unit is None:
                assert sector.sum() == 1 and sector[0]
                assert mode.sum() == 1 and mode[NO_OP_MODE[FLEET_LAYOUT[slot]]]
            else:
                assert sector.all() and mode.any() and unit.unit_type == FLEET_LAYOUT[slot]
        present_slot_counts.add(len(env.units))
        assert len(env.units) == sum(counts)
    assert present_slot_counts == set(range(14))


def test_absent_slots_never_act():
    """Garbage in the absent slots (even masked actions) changes nothing: same fire, units, reward."""
    runs = []
    for garbage in (False, True):
        env = WildfireEnv(map_source="synthetic", config_overrides=SMALL, fleet="1,1,1,0")
        env.reset(seed=4)
        rng = np.random.default_rng(0)
        rewards = []
        for _ in range(12):
            action = np.zeros(len(env.nvec), dtype=np.int64)
            for unit in env.units:  # present units: a fixed order to the busiest place
                action[2 * unit.slot], action[2 * unit.slot + 1] = 27, 0
            if garbage:
                for slot in range(N_SLOTS):
                    if env.slot_units[slot] is None:
                        action[2 * slot] = rng.integers(N_SECTORS)
                        action[2 * slot + 1] = rng.integers(len(MODES[FLEET_LAYOUT[slot]]))
            _, reward, term, trunc, info = env.step(action)
            rewards.append(reward)
            if term or trunc:
                break
        runs.append((env.fire.state.copy(), [(u.x, u.y) for u in env.units], rewards))
    assert np.array_equal(runs[0][0], runs[1][0])
    assert runs[0][1] == runs[1][1] and runs[0][2] == runs[1][2]


def test_absent_slot_status_blocks_are_zero():
    env = WildfireEnv(map_source="synthetic", config_overrides=SMALL, fleet="1,0,2,0")
    obs, _ = env.reset(seed=1)
    for _ in range(6):  # past alarm + turnout of the helicopter
        obs, *_ = env.step(np.zeros(len(env.nvec), dtype=np.int64))
    block = len(VEC_UNIT_FIELDS)
    for slot in range(N_SLOTS):
        part = obs["vec"][len(VEC_GLOBAL_FIELDS) + slot * block : len(VEC_GLOBAL_FIELDS) + (slot + 1) * block]
        if env.slot_units[slot] is None:
            assert not part.any()
    assert [u.uid for u in env.units] == ["heli_1", "handcrew_1", "handcrew_2"]


# ---------------------------------------------------------------- where the fleet comes from


def test_default_fleet_is_the_d140_fleet():
    env = WildfireEnv(map_source="synthetic", config_overrides=SMALL)
    _, info = env.reset(seed=0)
    assert info["fleet"] == "3,4,3,3"
    assert [u.uid for u in env.units] == [
        "heli_1", "heli_2", "heli_3", "engine_1", "engine_2", "engine_3", "engine_4",
        "handcrew_1", "handcrew_2", "handcrew_3", "drone_1", "drone_2", "drone_3",
    ]  # fmt: skip
    assert len(env.scenario.turnout_min) == 13


def test_fleet_sampler_keeps_the_rest_of_the_scenario():
    """A sampled fleet and its turnouts come from their own streams: ignitions, wind, hour ... do not depend on
    the fleet drawn (here: the normal ranges vs one unit of each type)."""
    on = load_config({"scenario": {"window": {"cells": 128}, "fleet_sampler": {"enabled": True}}})
    ones = {name: [1, 1] for name in on["scenario"]["fleet_sampler"]["counts"]}
    small = load_config(
        {"scenario": {"window": {"cells": 128}, "fleet_sampler": {"enabled": True, "counts": ones}}}
    )
    tiles = load_tiles("train", on, "synthetic")
    seen = set()
    for seed in range(20):
        a, _ = sample_scenario(np.random.default_rng(seed), on, tiles)
        b, _ = sample_scenario(np.random.default_rng(seed), small, tiles)
        assert fleet_label(b.fleet) == "1,1,1,1"
        assert (a.ignitions, a.wind_from_deg, a.start_hour, a.alarm_delay_min) == (
            b.ignitions, b.wind_from_deg, b.start_hour, b.alarm_delay_min,
        )  # fmt: skip
        ranges = on["scenario"]["fleet_sampler"]["counts"]
        assert all(lo <= a.fleet[name] <= hi for name, (lo, hi) in ranges.items())
        assert len(a.turnout_min) == sum(a.fleet.values())
        seen.add(fleet_label(a.fleet))
    assert len(seen) > 5
    assert sample_fleet(on["scenario"]["fleet_sampler"], np.random.default_rng(1)) == sample_fleet(
        on["scenario"]["fleet_sampler"], np.random.default_rng(1)
    )


def test_set_entry_keeps_its_fleet_and_fleet_flag_overrides_it():
    import yaml

    from src.mapprep.catalog import MAPS_DIR

    spec = yaml.safe_load((MAPS_DIR.parents[1] / "configs" / "val_set.yaml").read_text(encoding="utf-8"))[
        "scenarios"
    ][0]
    fixed = WildfireEnv(split="val")
    _, info = fixed.reset(seed=spec["sim_seed"], options={"spec": spec})
    assert info["fleet"] == "3,4,3,3"  # D140: the fixed fleet replaces the frozen set's v1 fleet (4d)
    env = WildfireEnv(split="val", config_overrides={"units": {"fleet_override": None}})
    _, info = env.reset(seed=spec["sim_seed"], options={"spec": spec})
    assert info["fleet"] == "2,2,0,2"  # without the override the set's own fleet: heli 2 · crew 2 · drone 2
    picked = WildfireEnv(split="val", config_overrides={"units": {"fleet_override": "3,4,0,3"}})
    _, info = picked.reset(seed=spec["sim_seed"], options={"spec": spec})
    assert info["fleet"] == "3,4,0,3" and len(picked.units) == 10
    leave = [u.arrive_min for u in picked.units]
    assert min(leave) >= spec["alarm_delay_min"]  # turnout drawn for the hand-picked fleet, after the alarm
