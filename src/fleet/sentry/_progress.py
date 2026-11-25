"""Where the training run is: follows the newest run folder's logs/train.jsonl (D228).

COMMANDER already writes one JSON record per line for every event of a run (D213, src/agents/_runlog.py), so SENTRY
only READS that file; it imports nothing from COMMANDER (the locked architecture, D169). Records used:
    plan        {stages: {name: decisions}}               → the run's total planned decisions
    rollout     {stage, decisions, planned, decisions_per_s, elapsed_h, eta_h, deadline_h}   (per curriculum stage)
    stage_end   {name, decisions}                         → decisions done in finished stages
    eval        {decisions, return_mean, baselines, burned_ha_mean, escape_rate}
    deadline / model_saved / crash, and any WARNING+ line → events for the admins

Efficient: the file is read incrementally from the last byte offset, so each heartbeat reads only the new lines
(a few hundred bytes), however long the run.
"""

from __future__ import annotations

import json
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
            self._done_stages, self.summary = {}, {"dir": newest.name}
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
                event = self._apply(rec)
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
            s.update(
                stage=rec.get("stage"),
                stage_decisions=rec.get("decisions"),
                stage_planned=rec.get("planned"),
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
        """Overall progress: finished stages + the current stage's decisions, over the whole plan."""
        s = self.summary
        planned = s.get("stages_planned")
        if not planned:
            return
        total = sum(planned.values())
        current = s.get("stage")
        done = sum(v for k, v in self._done_stages.items() if k != current)
        if current and current not in self._done_stages:
            done += int(s.get("stage_decisions") or 0)
        elif current in self._done_stages:
            done += self._done_stages[current]
        s["decisions"], s["planned"] = done, total
        s["percent"] = round(100.0 * done / total, 2) if total else None
        s["stages"] = [  # each curriculum stage with what is done of it (LOOKOUT's segmented bar)
            {
                "name": name,
                "planned": n,
                "done": self._done_stages.get(
                    name, int(s.get("stage_decisions") or 0) if name == current else 0
                ),
                "finished": name in self._done_stages,
            }
            for name, n in planned.items()
        ]
