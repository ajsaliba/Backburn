"""scripts/check_episode.py: accepts a well-formed episode, names each kind of broken field."""

from scripts.check_episode import check_episode, check_map
from src.contract import CONTRACT_VERSION


def _episode(**frame_overrides) -> dict:
    frame = {
        "t": 0,
        "fire": [[5, "BURNING"]],
        "units": [{"id": "heli_1", "type": "heli", "status": "idle", "x": -8000.0, "y": 300.0}],
        "events": [{"type": "ignite"}],
        "wind": {"speed": 5.0, "dir": 270},
        "metrics": {"burned_ha": 0.1},
    }
    frame.update(frame_overrides)
    header = {"map_id": "m", "policy": "nearest", "seed": 3, "config": {}, "start_hour": 10.0}
    return {"contract_version": CONTRACT_VERSION, "header": header, "frames": [frame]}


def test_valid_episode_passes():
    # A helicopter parked off the window (negative x) is fine: the helibase can be kilometres away.
    assert check_episode(_episode(), rows=4, cols=4) == []


def test_each_broken_field_is_reported():
    assert "outside" in check_episode(_episode(fire=[[16, "BURNING"]]), rows=4, cols=4)[0]
    assert "unknown cell state" in check_episode(_episode(fire=[[0, "SMOKE"]]), rows=4, cols=4)[0]
    assert "unknown event type" in check_episode(_episode(events=[{"type": "boom"}]), rows=4, cols=4)[0]
    assert "misses" in check_episode(_episode(units=[{"id": "heli_1"}]), rows=4, cols=4)[0]
    old = dict(_episode(), contract_version=CONTRACT_VERSION - 1)
    assert "contract_version" in check_episode(old, rows=4, cols=4)[0]


def test_map_layers_must_cover_the_grid():
    assert check_map({"size": [2, 2], "layers": {"fuel": [0, 0, 0, 0]}}) == []
    assert "3 values" in check_map({"size": [2, 2], "layers": {"fuel": [0, 0, 0]}})[0]
