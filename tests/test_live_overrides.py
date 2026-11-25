"""Live mode V5 (D197): the viewer's ignition / wind overrides and a wind shift mid-run, through src/server/live.py."""

import pytest

from src.server.live import LiveServer


@pytest.mark.slow
def test_ignition_wind_and_shift() -> None:
    live = LiveServer()
    first = live.start({"tile": "chouf_01", "seed": 13, "policy": "do_nothing", "hour": 10})
    fuel = first.env.window.fuel
    n = fuel.shape[0]
    r, c = next((r, c) for r in range(n // 2, n) for c in range(n // 2, n) if fuel[r, c] >= 0)
    s = live.start(
        {
            "tile": "chouf_01",
            "seed": 13,
            "policy": "do_nothing",
            "hour": 10,
            "ignition": [r, c],
            "wind": {"speed": 8, "dir": 90},
            "paused": True,
        }
    )
    assert s.paused.is_set()
    assert s.env.scenario.ignitions == [(r, c)]
    assert (s.env.scenario.wind_speed_mps, s.env.scenario.wind_from_deg) == (8.0, 90.0)
    assert (fuel == s.env.window.fuel).all(), "same tile + seed = same window"
    s.step()
    s._pending_wind = {"new_speed_mps": 12.0, "new_from_deg": 200.0}
    s.step()
    shifts = [e for f in s.env.recorder.frames for e in f["events"] if e["type"] == "wind_shift"]
    assert len(shifts) == 1 and shifts[0]["dir"] == 200.0


def test_unburnable_ignition_is_refused() -> None:
    live = LiveServer()
    s = live.start({"tile": "chouf_01", "seed": 13})
    fuel = s.env.window.fuel
    bad = next((r, c) for r in range(fuel.shape[0]) for c in range(fuel.shape[1]) if fuel[r, c] < 0)
    with pytest.raises(ValueError, match="cannot burn"):
        live.start({"tile": "chouf_01", "seed": 13, "ignition": list(bad)})
