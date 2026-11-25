"""The run's own clock: wall-clock time MINUS the time an operator kept the run paused (D229).

Why: the 72-hour budget (`budget.hours`, `budget.stop_at_hours`, D210) is measured with time.monotonic(), and that clock
keeps running while the operating system has the training's processes suspended. An admin who pauses a run for 2 hours
through FLEETWATCH (D228) would otherwise take 2 hours away from it. With this clock, a pause pauses the budget too:
the deadline, the elapsed time, the speed and the ETA all leave the paused time out.

How the paused time gets here: nothing inside a suspended process can measure its own suspension, so whoever pauses
it writes it down. SENTRY keeps a small JSON file in the run folder (name: configs/training.yaml `budget.pause_file`):

    {"paused_s": 7212.4, "paused": false, "since": null, "updated": 1764081234.5, "writer": "SENTRY"}

`paused_s` is the total paused time so far. SENTRY writes it BEFORE it resumes the processes, so the first thing the
training sees after waking up is already the right total. COMMANDER only reads the file and imports nothing from
SENTRY (the locked architecture, D169); no file = never paused = the plain wall clock, exactly as before.

Cheap: the file is looked at (one `stat`) at most every `budget.pause_recheck_s` seconds, and read only when it changed.
The deadline check asks for a fresh look before it ends a run, so a stale value can never stop a run early.
"""

from __future__ import annotations

import json
import time
from collections.abc import Callable
from pathlib import Path


class _RunClock:
    """Active seconds since the run started: monotonic time minus the paused time in the pause file."""

    def __init__(self, recheck_s: float = 5.0, now: Callable[[], float] = time.monotonic):
        self._now = now
        self._start = now()
        self._recheck = recheck_s
        self._file: Path | None = None
        self._paused = 0.0
        self._looked = -float("inf")  # when the file was last looked at (monotonic)
        self._mtime: float | None = None

    def attach(self, pause_file: Path) -> None:
        """Follow this pause file (the run folder exists only after the clock started)."""
        self._file = pause_file
        self._looked = -float("inf")

    def paused_s(self, fresh: bool = False) -> float:
        """Total paused seconds the supervisor reported (0 without a pause file)."""
        if self._file is not None and (fresh or self._now() - self._looked >= self._recheck):
            self._looked = self._now()
            self._paused = self._read()
        return self._paused

    def active_s(self, fresh: bool = False) -> float:
        """Seconds the run has really been running."""
        return max(self._now() - self._start - self.paused_s(fresh), 0.0)

    def past(self, budget_s: float) -> bool:
        """True once the run has been active for budget_s seconds. A fresh look before saying yes, because a cached
        paused time from before a long pause would otherwise end the run the moment it resumes."""
        return self.active_s() >= budget_s and self.active_s(fresh=True) >= budget_s

    def _read(self) -> float:
        """The file's paused_s; the last good value when the file is missing, unchanged or half-written."""
        try:
            mtime = self._file.stat().st_mtime
            if mtime == self._mtime:
                return self._paused
            value = float(json.loads(self._file.read_text(encoding="utf-8"))["paused_s"])
        except (OSError, ValueError, KeyError, TypeError):
            return self._paused
        self._mtime = mtime
        return max(value, self._paused)  # the total only grows; never give back time already granted
