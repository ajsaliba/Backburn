"""scripts/check_episode.py: accepts a well-formed format v2 episode, names each kind of broken field."""

from scripts.check_episode import check_episode, check_map
from src.contract import CONTRACT_VERSION, EPISODE_FORMAT_VERSION, EPISODE_HEADER_KEYS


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
        "metrics": {"burned_ha": 0.1},
    }
    frame.update(frame_overrides)
    header = {key: None for key in EPISODE_HEADER_KEYS}
    header.update(statuses=["idle", "traveling", "working"], decision_every_min=5)
    return {
        "format_version": EPISODE_FORMAT_VERSION,
        "contract_version": CONTRACT_VERSION,
        "header": header,
        "frames": [frame],
        "ending": {"t": 0, "reason": "fire_out"},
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
