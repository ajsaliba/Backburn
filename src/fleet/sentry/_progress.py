"""Where the training run is: follows the newest run folder's logs/train.jsonl (D228).

COMMANDER already writes one JSON record per line for every event of a run (D213, src/agents/_runlog.py), so SENTRY
only READS that file; it imports nothing from COMMANDER (the locked architecture, D169). Records used:
    plan        {stages: {name: decisions}, hours}         → the run's planned decisions per stage, its budget
    rollout     {stage, decisions, planned, decisions_per_s, elapsed_h, eta_h, deadline_h, paused_h}
                RUN-WIDE numbers: `decisions` is the model's step counter, which keeps counting across stages
                (reset_num_timesteps=False), `planned` the whole plan, `eta_h` the time the rest of the PLAN needs.
                The current stage's share is derived here: decisions − the decisions of the finished stages.
    stage_end   {name, decisions}                         → decisions done IN that stage
    eval        {decisions, return_mean, baselines, burned_ha_mean, escape_rate}
    deadline / model_saved / crash, and any WARNING+ line → events for the admins

Efficient: the file is read incrementally from the last byte offset, so each heartbeat reads only the new lines
(a few hundred bytes), however long the run.
"""

from __future__ import annotations

import json
import math
from pathlib import Path

_LOG = Path("logs") / "train.jsonl"
_ALERT_LEVELS = ("WARNING", "ERROR", "CRITICAL")


class _RunWatcher:
    def __init__(self, runs_dir: Path, since: float):
        self._runs_dir, self._since = runs_dir, since
        self.run_dir: Path | None = None
        self._offset = 0
        self._partial = b""
        self._done_stages: dict[str, int] = {}
        self._run_done: int | None = None  # the last rollout's run-wide decision count
        self.summary: dict = {}

    def _find_run(self) -> Path | None:
        """Newest run folder (names start with a yyyymmdd-HHMM stamp) created after `since`, holding train.jsonl."""
        if not self._runs_dir.is_dir():
            return None
        candidates = [
            d
            for d in self._runs_dir.iterdir()
            if d.is_dir() and (d / _LOG).exists() and d.stat().st_ctime >= self._since - 60
        ]
        return max(candidates, key=lambda d: d.name, default=None)

    def poll(self) -> list[dict]:
        """Read the new lines; return the events worth telling the admins (each {level, message})."""
        newest = self._find_run()
        if newest is not None and newest != self.run_dir:  # first run seen, or a new run started: start over
            self.run_dir, self._offset, self._partial = newest, 0, b""
            self._done_stages, self._run_done, self.summary = {}, None, {"dir": newest.name}
        if self.run_dir is None:
            return []
        try:
            with open(self.run_dir / _LOG, "rb") as fh:
                fh.seek(self._offset)
                data = fh.read()
                self._offset = fh.tell()
        except OSError:
            return []
        lines = (self._partial + data).split(b"\n")
        self._partial = lines.pop()  # an incomplete last line waits for the next poll
        events = []
        for raw in lines:
            try:
                rec = json.loads(raw)
            except (json.JSONDecodeError, UnicodeDecodeError):
                continue
            if isinstance(rec, dict):
                event = self._apply(_finite(rec))
                if event:
                    events.append(event)
        self._update_totals()
        return events

    def _apply(self, rec: dict) -> dict | None:
        """Fold one record into the summary; return an event for the admins if it deserves one."""
        s, kind = self.summary, rec.get("event")
        s["last_time"] = rec.get("time")
        if kind == "plan" and isinstance(rec.get("stages"), dict):
            s["stages_planned"] = {k: int(v) for k, v in rec["stages"].items()}
            if rec.get("hours") is not None:
                s["budget_h"] = float(rec["hours"])
        elif kind == "rollout":
            if rec.get("decisions") is not None:
                self._run_done = int(rec["decisions"])
            s.update(
                stage=rec.get("stage"),
                decisions_per_s=rec.get("decisions_per_s"),
                elapsed_h=rec.get("elapsed_h"),
                eta_h=rec.get("eta_h"),
                deadline_h=rec.get("deadline_h"),
                paused_h=rec.get("paused_h"),
            )
        elif kind == "stage_end":
            self._done_stages[str(rec.get("name"))] = int(rec.get("decisions") or 0)
        elif kind == "eval":
            s["eval"] = {
                k: rec.get(k)
                for k in ("decisions", "return_mean", "burned_ha_mean", "escape_rate", "baselines")
            }
        elif kind == "model_saved":
            s["finished"] = True
            return {"level": "INFO", "message": rec.get("message", "model saved")}
        elif kind == "crash":
            s["crashed"] = True
            return {"level": "CRITICAL", "message": rec.get("message", "training crashed")}
        if rec.get("component") == "COMMANDER" and kind in ("rollout", "stage_end", "checks"):
            s["message"] = rec.get("message")
        if rec.get("level") in _ALERT_LEVELS and kind != "crash":
            return {
                "level": rec["level"],
                "message": f"{rec.get('component', '?')}: {rec.get('message', '')}",
            }
        return None

    def _update_totals(self) -> None:
        """Overall and per-stage progress from the finished stages and the last run-wide decision count."""
        s = self.summary
        planned = s.get("stages_planned")
        if not planned:
            return
        total = sum(planned.values())
        current = s.get("stage")
        finished = sum(v for k, v in self._done_stages.items() if k != current)
        if current in self._done_stages:  # its stage_end came after its last rollout
            stage_done = self._done_stages[current]
        elif self._run_done is not None:
            stage_done = max(self._run_done - finished, 0)
        else:
            stage_done = 0
        done = finished + stage_done
        s["decisions"], s["planned"] = done, total
        s["percent"] = round(100.0 * done / total, 2) if total else None
        if current in planned:
            s["stage_decisions"], s["stage_planned"] = stage_done, planned[current]
            speed = s.get("decisions_per_s") or 0
            left = max(planned[current] - stage_done, 0)
            s["stage_eta_h"] = round(left / speed / 3600, 3) if speed > 0 else None
        s["stages"] = [  # each curriculum stage with what is done of it (LOOKOUT's segmented bar)
            {
                "name": name,
                "planned": n,
                "done": self._done_stages.get(name, stage_done if name == current else 0),
                "finished": name in self._done_stages,
            }
            for name, n in planned.items()
        ]


def _finite(rec: dict) -> dict:
    """The record with every non-finite number (inf, nan) replaced by None.

    Why: COMMANDER logs `deadline_h = inf` when budget.stop_at_hours is off and `eta_h = inf` at zero speed, and Python's
    json writes them as `Infinity`/`NaN`. Passed on, the hub's snapshot would carry them too, and a browser's JSON.parse
    refuses the WHOLE snapshot: LOOKOUT would freeze on its last picture. Unknown = None, which LOOKOUT shows as "—"."""
    return {k: (None if isinstance(v, float) and not math.isfinite(v) else v) for k, v in rec.items()}
