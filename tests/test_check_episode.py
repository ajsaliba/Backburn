"""scripts/check_episode.py: accepts a well-formed format v2 episode, names each kind of broken field."""

from scripts.check_episode import EPISODE_METRIC_KEYS, check_episode, check_map
from src.contract import CONTRACT_VERSION, EPISODE_FORMAT_VERSION, EPISODE_HEADER_KEYS

METRICS = dict.fromkeys(EPISODE_METRIC_KEYS, 0.0)


def _unit(**overrides) -> dict:
    unit = {
        "id": "heli_1",
        "type": "heli",
        "status": "idle",
        "x": -8000.0,
        "y": 300.0,
        "order": [0, "HOLD"],
        "path": [[-8000.0, 300.0]],
        "target": None,
        "water_L": 3000.0,
        "fuel": 150.0,
        "reason": "turnout",
    }
    unit.update(overrides)
    return unit


def _episode(**frame_overrides) -> dict:
    frame = {
        "t": 0,
        "fire": [[5, "BURNING"]],
        "units": [_unit()],
        "events": [{"type": "ignite"}],
        "wind": {"speed": 5.0, "dir": 270},
        "metrics": dict(METRICS),
    }
    frame.update(frame_overrides)
    header = {key: None for key in EPISODE_HEADER_KEYS}
    header.update(
        statuses=["idle", "traveling", "working"], decision_every_min=5, max_min=360, start_hour=10.0,
        map={"k_rot90": 0, "flip": False, "window_cells": 4},
    )  # fmt: skip
    return {
        "format_version": EPISODE_FORMAT_VERSION,
        "contract_version": CONTRACT_VERSION,
        "header": header,
        "frames": [frame],
        "ending": {"t": 0, "reason": "stopped"},
    }


def test_valid_episode_passes():
    # A helicopter parked off the window (negative x) is fine: the helibase can be kilometres away.
    assert check_episode(_episode(), rows=4, cols=4) == []
    decision = {"k": 0, "units": [{"id": "heli_1", "order": [0, "HOLD"]}]}
    assert check_episode(_episode(decision=decision), rows=4, cols=4) == []
    crew = {"x": 10.0, "y": 20.0, "on_foot": True, "path": [[0.0, 0.0], [10.0, 20.0]]}
    engine = _unit(id="engine_1", type="engine", fuel=None, crew=crew)
    assert check_episode(_episode(units=[engine]), rows=4, cols=4) == []


def test_each_broken_field_is_reported():
    assert "outside" in check_episode(_episode(fire=[[16, "BURNING"]]), rows=4, cols=4)[0]
    assert "unknown cell state" in check_episode(_episode(fire=[[0, "SMOKE"]]), rows=4, cols=4)[0]
    assert "unknown event type" in check_episode(_episode(events=[{"type": "boom"}]), rows=4, cols=4)[0]
    assert "misses" in check_episode(_episode(units=[{"id": "heli_1"}]), rows=4, cols=4)[0]
    old = dict(_episode(), contract_version=CONTRACT_VERSION - 1)
    assert "contract_version" in check_episode(old, rows=4, cols=4)[0]


def test_format_v2_fields_are_checked():
    v1 = dict(_episode(), format_version=None)
    assert "format_version" in check_episode(v1, rows=4, cols=4)[0]
    far = _unit(path=[[0.0, 0.0], [10.0, 10.0]])  # does not end at the unit's x, y
    assert "path does not end" in check_episode(_episode(units=[far]), rows=4, cols=4)[0]
    assert "not in the header" in check_episode(_episode(units=[_unit(status="flying")]), rows=4, cols=4)[0]
    walk = {"x": 10.0, "y": 20.0, "on_foot": True, "path": [[0.0, 0.0]]}
    assert "crew" in check_episode(_episode(units=[_unit(crew=walk)]), rows=4, cols=4)[0]
    late = _episode(t=3, decision={"k": 0, "units": [{"id": "heli_1"}]})
    late["ending"]["t"] = 3
    assert "not a decision minute" in check_episode(late, rows=4, cols=4)[0]
    no_end = dict(_episode(), ending=None)
    assert "ending" in check_episode(no_end, rows=4, cols=4)[0]


def test_map_layers_must_cover_the_grid():
    assert check_map({"size": [2, 2], "layers": {"fuel": [0, 0, 0, 0]}}) == []
    assert "3 values" in check_map({"size": [2, 2], "layers": {"fuel": [0, 0, 0]}})[0]


def _frames(*frames: dict) -> dict:
    """An episode of several frames (t = 0, 1, ...), each frame given as overrides of the default one."""
    episode = _episode()
    base = episode["frames"][0]
    episode["frames"] = [{**base, "t": t, "fire": [], "events": [], **f} for t, f in enumerate(frames)]
    episode["ending"]["t"] = len(frames) - 1
    return episode


def test_step6_header_and_metrics_are_checked():
    rotated = _episode()
    rotated["header"]["map"]["k_rot90"] = 1
    assert check_episode(rotated, rows=4, cols=4) == []  # training episodes may be rotated
    assert "true north" in check_episode(rotated, rows=4, cols=4, true_north=True)[0]
    old = _episode(metrics={"burned_ha": 0.1})
    assert "metrics" in check_episode(old, rows=4, cols=4)[0]


def test_step6_paths_are_continuous():
    jump = _frames({}, {"units": [_unit(x=-7000.0, path=[[-7000.0, 300.0]])]})
    assert "path starts" in check_episode(jump, rows=4, cols=4)[0]
    flown = _frames({}, {"units": [_unit(x=-7000.0, path=[[-8000.0, 300.0], [-7000.0, 300.0]])]})
    assert check_episode(flown, rows=4, cols=4) == []


def test_step6_fire_diffs_follow_the_simulator():
    revive = _frames({"fire": [[5, "BURNING"]]}, {"fire": [[5, "BURNED"]]}, {"fire": [[5, "UNBURNED"]]})
    assert "is not a change" in check_episode(revive, rows=4, cols=4)[0]
    wet = _frames({}, {"fire": [[0, "WET"]]})  # no drop or spray that minute
    assert "turned WET" in check_episode(wet, rows=4, cols=4)[0]
    dropped = _frames(
        {}, {"fire": [[0, "WET"], [1, "WET"]], "events": [{"type": "drop", "x": 20.0, "y": 10.0}]}
    )
    assert check_episode(dropped, rows=4, cols=4) == []
    cut = _frames({}, {"fire": [[2, "FIREBREAK"]]})
    assert "firebreak events" in check_episode(cut, rows=4, cols=4)[0]
    cut_ok = _frames(
        {}, {"fire": [[2, "FIREBREAK"]], "events": [{"type": "firebreak", "x": 75.0, "y": 15.0}]}
    )
    assert check_episode(cut_ok, rows=4, cols=4) == []
    put_out = _frames(
        {"fire": [[5, "BURNING"]]}, {"events": [{"type": "extinguish", "x": 45.0, "y": 45.0, "cell": 5}]}
    )
    assert "extinguish" in check_episode(put_out, rows=4, cols=4)[0]


def test_step6_ending_matches_the_fire():
    still = _frames({"fire": [[5, "BURNING"]]})
    still["ending"]["reason"] = "fire_out"
    assert "still burn" in check_episode(still, rows=4, cols=4)[0]
    out = _frames({"fire": [[5, "BURNING"]]}, {"fire": [[5, "BURNED"]]})
    out["ending"]["reason"] = "fire_out"
    assert check_episode(out, rows=4, cols=4) == []
    inner = _frames({"fire": [[5, "BURNING"]], "events": [{"type": "escape"}]})
    inner["ending"]["reason"] = "escaped"  # cell 5 is not on the 4 × 4 border
    assert "escaped" in check_episode(inner, rows=4, cols=4)[0]
    early = _frames({})
    early["ending"]["reason"] = "time_limit"
    assert "time_limit" in check_episode(early, rows=4, cols=4)[0]
