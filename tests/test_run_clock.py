"""COMMANDER's run clock (D229): paused time reported in the pause file is left out of the budget.

No torch needed: `src/agents/_clock.py` is plain Python, so these run on every machine (the deadline callback that
uses it, `train._Deadline`, is tested in test_agents.py where stable-baselines3 is installed)."""

from __future__ import annotations

import json

from src.agents._clock import _RunClock


class FakeTime:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t


def _ledger(path, paused_s, bump=0.0):
    path.write_text(json.dumps({"paused_s": paused_s, "paused": False}), encoding="utf-8")
    import os

    st = path.stat()
    os.utime(path, (st.st_atime, st.st_mtime + bump))  # a distinct mtime even on coarse file systems


def test_no_pause_file_is_the_plain_wall_clock(tmp_path):
    now = FakeTime()
    clock = _RunClock(recheck_s=5, now=now)
    clock.attach(tmp_path / "pause_ledger.json")  # never written: the run was never paused
    now.t += 3600
    assert clock.active_s() == 3600 and clock.paused_s() == 0


def test_paused_time_is_left_out(tmp_path):
    now, path = FakeTime(), tmp_path / "pause_ledger.json"
    clock = _RunClock(recheck_s=5, now=now)
    clock.attach(path)
    now.t += 10 * 3600  # 10 h of wall clock ...
    _ledger(path, 2 * 3600)  # ... of which an admin kept it paused for 2 h
    assert clock.active_s() == 8 * 3600
    assert not clock.past(72 * 3600)


def test_the_deadline_never_fires_on_a_stale_paused_time(tmp_path):
    """The run is at 71.9 h, then paused 5 h. On resume the cached paused time is from before the pause:
    without a fresh look the run would end at once. `past` looks again before saying yes."""
    now, path = FakeTime(), tmp_path / "pause_ledger.json"
    clock = _RunClock(recheck_s=1e9, now=now)  # cache "forever": only a fresh look can see the new total
    clock.attach(path)
    now.t += 71.9 * 3600
    assert not clock.past(72 * 3600)  # caches paused_s = 0
    now.t += 5 * 3600  # suspended for 5 h
    _ledger(path, 5 * 3600, bump=1)  # SENTRY wrote this before resuming the processes
    assert clock.active_s() >= 72 * 3600  # the stale cached value alone would say "past"
    assert not clock.past(72 * 3600)  # but the deadline looks again
    assert round(clock.active_s() / 3600, 1) == 71.9


def test_half_written_or_shrinking_files_keep_the_last_good_total(tmp_path):
    now, path = FakeTime(), tmp_path / "pause_ledger.json"
    clock = _RunClock(recheck_s=0, now=now)
    clock.attach(path)
    _ledger(path, 120)
    assert clock.paused_s() == 120
    path.write_text('{"paused_s": 4', encoding="utf-8")  # cut in the middle
    assert clock.paused_s() == 120
    _ledger(path, 30, bump=2)  # a smaller total would give time back: never
    assert clock.paused_s() == 120
    _ledger(path, 300, bump=3)
    assert clock.paused_s() == 300


def test_the_file_is_looked_at_only_every_recheck_seconds(tmp_path):
    now, path = FakeTime(), tmp_path / "pause_ledger.json"
    clock = _RunClock(recheck_s=5, now=now)
    clock.attach(path)
    assert clock.paused_s() == 0
    _ledger(path, 60)
    now.t += 1
    assert clock.paused_s() == 0  # within 5 s: the cached value
    now.t += 5
    assert clock.paused_s() == 60
    assert clock.active_s() == 0  # 6 s of wall clock, 60 s paused: never negative
