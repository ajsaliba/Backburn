"""Live mode V6: one session per start, closed when the viewer leaves, a reconnect continues from the frames it has,
and the chosen ignition is the only fire in the first recorded frame (src/server/live.py)."""

from src.server.live import LiveServer, _from_frame


def test_from_frame_parses_the_reconnect_point() -> None:
    assert _from_frame("from=12") == 12
    assert _from_frame("a=1&from=7") == 7
    assert _from_frame("") == 0
    assert _from_frame("from=x") == 0


def test_close_stops_only_that_session() -> None:
    live = LiveServer()
    first = live.start({"tile": "chouf_01", "seed": 13, "paused": True})
    second = live.start({"tile": "chouf_01", "seed": 13, "paused": True})
    assert first.stopped.is_set(), "a new start replaces the previous session"
    live._close(first.session_id)  # an old page closing late must not stop the new run
    assert live.session is second and not second.stopped.is_set()
    live._close(second.session_id)
    assert second.stopped.is_set() and live.session is None


def test_chosen_ignition_replaces_the_sampled_one_before_frame_0() -> None:
    live = LiveServer()
    sampled = live.start({"tile": "chouf_01", "seed": 13, "hour": 10})
    fuel = sampled.env.window.fuel
    n = fuel.shape[0]
    old = set(sampled.env.scenario.ignitions)
    r, c = next(
        (r, c) for r in range(n // 4, n) for c in range(n // 4, n) if fuel[r, c] >= 0 and (r, c) not in old
    )
    s = live.start({"tile": "chouf_01", "seed": 13, "hour": 10, "ignition": [r, c]})
    burning = {idx for idx, state in s.env.recorder.frames[0]["fire"] if state == "BURNING"}
    assert burning == {r * n + c}, (
        f"frame 0 burns {sorted(burning)}, expected only the chosen cell {r * n + c}"
    )
