"""Training logs (D213): what every component of the system is doing, at every stage of a run.

Where: experiments/<run>/logs/
    train.log    + train.jsonl      the learner process (setup, behaviour cloning, every PPO rollout and update, the end)
    worker_<k>.log + worker_<k>.jsonl  each simulator worker (one block per finished episode: scenario, fire, units,
                                      reward; with file_level DEBUG one line per decision)

Every line says when, which process, which curriculum stage and WHICH COMPONENT it is about:
    2026-11-21 03:12:44 | INFO  | main     | windy  | COMMANDER   | rollout 812: 2.49 M / 19.44 M decisions ...
The .jsonl twin holds the same records as JSON (one per line) with the numbers as fields, for plotting or grep.

Why it reads like this: COMMANDER may only use what the other components already give it (the locked architecture,
D169), and that is enough to see each one at work without touching them:
    LOGBOOK    run folder, commit, simulator version          ALMANAC   the configuration and the run plan
    AFTERBURNER worker processes, threads, memory              PACT      action dims and how much of them the mask allows
    ATLAS      which tile, rotation, window an episode uses    ARENA     scenario, reset/step time, reward terms, ending
    EMBER      burned area, crown fire, fire intensity         VANGUARD  fleet, unit statuses, orders, water, flight, crews
    DOCTRINE   the teacher of behaviour cloning                COMMANDER behaviour cloning, PPO rollouts and updates
Messages that the simulator's own modules log themselves (e.g. ARENA re-drawing an ignition) are tagged with their
component from their module name (`_COMPONENT_OF`).

All numbers about how much to log are in configs/training.yaml `logging`.
"""

from __future__ import annotations

import ctypes
import json
import logging
import logging.handlers
import multiprocessing
import os
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

import gymnasium as gym
import numpy as np
from stable_baselines3.common.callbacks import BaseCallback
from stable_baselines3.common.logger import KVWriter

# Module name prefix → component (docs/system/components.yaml); the first match wins, so longer prefixes come first.
_COMPONENT_OF = [
    ("src.env.recorder", "CHRONICLE"), ("src.env", "ARENA"),
    ("src.units.pathing", "WAYFINDER"), ("src.units.roadgraph", "WAYFINDER"), ("src.units.route_memo", "WAYFINDER"),
    ("src.units.grid", "WAYFINDER"), ("src.units", "VANGUARD"), ("src.fire", "EMBER"), ("src.mapprep", "ATLAS"),
    ("src.config", "ALMANAC"), ("src.contract", "PACT"), ("src.policies", "PACT"), ("src.accel", "AFTERBURNER"),
    ("src.parallel", "AFTERBURNER"), ("src.experiments", "LOGBOOK"), ("src.baselines", "DOCTRINE"),
    ("src.eval", "VERDICT"), ("src.agents", "COMMANDER"), ("stable_baselines3", "COMMANDER"),
    ("sb3_contrib", "COMMANDER"), ("py.warnings", "PYTHON"),
]  # fmt: skip
_TEXT_FORMAT = "%(asctime)s | %(levelname)-5s | %(proc)-8s | %(stage)-6s | %(component)-11s | %(message)s"
_STATE = {"proc": "main", "stage": "setup"}  # this process's name and current stage, shown on every line
_HANDLER_MARK = "_wildfire_runlog"  # handlers we added, so a second setup in the same process replaces them


def _set_stage(name: str) -> None:
    """The curriculum stage (or "setup", "bc", "end") shown on every following line of this process."""
    _STATE["stage"] = name


def _log(component: str, event: str, message: str, level: int = logging.INFO, **fields) -> None:
    """One record about `component`: a readable `message` for the .log, `event` + `fields` for the .jsonl."""
    exc_info = fields.pop("exc_info", None)  # a traceback goes to the record, not into the fields
    logging.getLogger(f"wildfire.{component}").log(
        level, message, exc_info=exc_info, extra={"component": component, "event": event, "fields": fields}
    )


def _component_of(logger_name: str) -> str:
    for prefix, component in _COMPONENT_OF:
        if logger_name.startswith(prefix):
            return component
    return logger_name.split(".")[0].upper()


class _Tag(logging.Filter):
    """Adds process, stage and component to every record (also to records of modules that know nothing about us)."""

    def filter(self, record: logging.LogRecord) -> bool:
        if not hasattr(record, "component"):
            record.component = _component_of(record.name)
            record.event, record.fields = "message", {}
        record.proc, record.stage = _STATE["proc"], _STATE["stage"]
        return True


class _JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        row = {
            "time": self.formatTime(record, "%Y-%m-%dT%H:%M:%S"),
            "level": record.levelname,
            "proc": record.proc,
            "stage": record.stage,
            "component": record.component,
            "event": record.event,
            "message": record.getMessage(),
            **record.fields,
        }
        if record.exc_info:
            row["traceback"] = self.formatException(record.exc_info)
        return json.dumps(row, default=str)


def _setup(log_dir: Path, stem: str, cfg: dict, proc: str, console: bool) -> None:
    """Send this process's records to <log_dir>/<stem>.log and .jsonl (rotated), and to the console if asked.

    The root logger only passes WARNING and above from libraries (Numba, matplotlib ... are chatty at DEBUG); our own
    records ("wildfire.*") pass at every level and the simulator's modules ("src.*") at `sim_modules_level`."""
    _STATE["proc"] = proc
    log_dir.mkdir(parents=True, exist_ok=True)
    root = logging.getLogger()
    for handler in [h for h in root.handlers if getattr(h, _HANDLER_MARK, False)]:
        root.removeHandler(handler)
        handler.close()
    size, backups = int(cfg["max_file_mb"] * 1024 * 1024), int(cfg["backups"])
    handlers: list[logging.Handler] = []
    for suffix, formatter in (
        (".log", logging.Formatter(_TEXT_FORMAT, "%Y-%m-%d %H:%M:%S")),
        (".jsonl", _JsonFormatter()),
    ):
        handler = logging.handlers.RotatingFileHandler(
            log_dir / f"{stem}{suffix}", maxBytes=size, backupCount=backups, encoding="utf-8"
        )
        handler.setFormatter(formatter)
        handler.setLevel(cfg["file_level"])
        handlers.append(handler)
    if console:
        stream = logging.StreamHandler(sys.stdout)
        stream.setFormatter(logging.Formatter(_TEXT_FORMAT, "%H:%M:%S"))
        stream.setLevel(cfg["console_level"])
        handlers.append(stream)
    for handler in handlers:
        handler.addFilter(_Tag())
        setattr(handler, _HANDLER_MARK, True)
        root.addHandler(handler)
    root.setLevel(logging.WARNING)
    logging.getLogger("wildfire").setLevel(logging.DEBUG)
    logging.getLogger("src").setLevel(cfg["sim_modules_level"])
    logging.captureWarnings(True)


def _in_worker_process() -> bool:
    """True inside a SubprocVecEnv worker (spawned), False in the learner (and in single-process tests)."""
    return multiprocessing.current_process().name != "MainProcess"


def _ram_used() -> tuple[float, float] | None:
    """(used GB, total GB) of this machine's RAM, without extra packages; None if unknown."""
    try:
        if os.name == "nt":

            class _Mem(ctypes.Structure):
                _fields_ = [("length", ctypes.c_ulong), ("load", ctypes.c_ulong), ("total", ctypes.c_ulonglong),
                            ("avail", ctypes.c_ulonglong), ("tp", ctypes.c_ulonglong), ("ap", ctypes.c_ulonglong),
                            ("tv", ctypes.c_ulonglong), ("av", ctypes.c_ulonglong), ("ext", ctypes.c_ulonglong)]  # fmt: skip

            mem = _Mem()
            mem.length = ctypes.sizeof(_Mem)
            ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(mem))
            return (mem.total - mem.avail) / 2**30, mem.total / 2**30
        info = dict(
            line.split(":", 1) for line in Path("/proc/meminfo").read_text().splitlines() if ":" in line
        )
        total, avail = (int(info[k].split()[0]) / 2**20 for k in ("MemTotal", "MemAvailable"))
        return total - avail, total
    except (OSError, KeyError, ValueError, AttributeError):
        return None


# ---------------------------------------------------------------- inside a simulator worker: one env, its episodes


class _LoggedEnv(gym.Wrapper):
    """Wraps one WildfireEnv and logs what its components did in every episode (worker log), and hands a compact
    summary to the learner in the last step's info (`info["episode_log"]`) for the per-rollout picture.

    Reads only what the env already gives: its `scenario`, `fleet`, `action_masks()` and the step `info`."""

    def __init__(self, env: gym.Env, cfg: dict, worker: str):
        super().__init__(env)
        self._cfg, self._worker, self._episodes = cfg, worker, 0
        self._open = False

    def action_masks(self) -> np.ndarray:
        return self.env.action_masks()

    def reset(self, **kwargs):
        try:
            return self._reset(**kwargs)
        except BaseException:
            self._crash("reset")
            raise

    def step(self, action):
        try:
            return self._step(action)
        except BaseException:
            self._crash("step")
            raise

    def _crash(self, where: str) -> None:
        """The traceback goes into THIS worker's log (the learner only sees a broken pipe), with the scenario."""
        sc = getattr(self.env, "scenario", None)
        _log("ARENA", "worker_crash",
             f"worker {self._worker} crashed in env.{where} (episode {self._episodes + 1}, decision {getattr(self, '_steps', 0)}, "
             f"tile {getattr(sc, 'tile_id', '?')}); traceback below", logging.CRITICAL, exc_info=True,
             worker=self._worker, episode=self._episodes + 1, tile=getattr(sc, "tile_id", None),
             scenario=sc.to_dict() if sc is not None else None)  # fmt: skip
        for handler in logging.getLogger().handlers:
            handler.flush()

    def _reset(self, **kwargs):
        start = time.perf_counter()
        obs, info = self.env.reset(**kwargs)
        self._reset_ms = 1000 * (time.perf_counter() - start)
        mask = self.env.action_masks()
        self._mask_share = float(mask.mean())
        self._steps, self._step_s, self._return = 0, 0.0, 0.0
        self._terms: dict[str, float] = defaultdict(float)
        self._orders: dict[str, tuple] = {}
        self._changes, self._unit_decisions = 0, 0
        self._status: dict[str, Counter] = defaultdict(Counter)  # unit type → statuses seen at decisions
        self._open = True
        sc = self.env.scenario
        _log("ARENA", "episode_start",
            f"episode {self._episodes + 1} reset in {self._reset_ms:.0f} ms: tile {sc.tile_id}, start {sc.start_hour:05.2f} h, "
            f"wind {sc.wind_speed_mps:.1f} m/s from {sc.wind_from_deg:.0f} deg, moisture {sc.moisture}",
            logging.DEBUG, episode=self._episodes + 1, tile=sc.tile_id, reset_ms=round(self._reset_ms, 1))  # fmt: skip
        return obs, info

    def _step(self, action):
        start = time.perf_counter()
        obs, reward, terminated, truncated, info = self.env.step(action)
        self._step_s += time.perf_counter() - start
        self._steps += 1
        self._return += float(reward)
        for key, value in (info.get("reward_terms") or {}).items():
            self._terms[key] += float(value)
        for unit in info.get("units", []):
            order = tuple(unit.get("order") or ())
            if unit["id"] in self._orders and order != self._orders[unit["id"]]:
                self._changes += 1  # a new (sector, mode): the unit re-plans (Phase 4e)
            self._orders[unit["id"]] = order
            self._unit_decisions += 1
            self._status[unit["type"]][unit["status"]] += 1
        every = int(self._cfg["decision_every"])
        if every and self._steps % every == 0:
            units = " ".join(f"{u['id']}:{(u.get('order') or ['?', '?'])[0]}/{(u.get('order') or ['?', '?'])[1]}:{u['status']}"
                             for u in info.get("units", []))  # fmt: skip
            _log("ARENA", "decision",
                f"decision {self._steps} t={info.get('t_min')} min reward {reward:+.3f} burned {info['burned_ha']:.1f} ha | {units}",
                logging.DEBUG, episode=self._episodes + 1, decision=self._steps, reward=float(reward),
                burned_ha=info["burned_ha"], terms=info.get("reward_terms"))  # fmt: skip
        if terminated or truncated:
            info = dict(info, episode_log=self._finish(info, terminated, truncated))
        return obs, reward, terminated, truncated, info

    def _finish(self, info: dict, terminated: bool, truncated: bool) -> dict:
        """Log the episode block (every `episode_every` episodes) and return the compact summary for the learner."""
        self._episodes += 1
        self._open = False
        sc, fleet = self.env.scenario, getattr(self.env, "episode_fleet", None)
        ending = "escaped" if info.get("escaped") else "fire_out" if terminated else "time_limit"
        step_ms = 1000 * self._step_s / max(self._steps, 1)
        change_rate = self._changes / max(self._unit_decisions - len(self._orders), 1)
        statuses = {
            t: {s: round(n / max(sum(c.values()), 1), 3) for s, n in c.most_common()}
            for t, c in self._status.items()
        }  # unit type → share of its decisions in each status
        summary = {
            "episode": self._episodes, "worker": self._worker, "tile": sc.tile_id, "ending": ending,
            "decisions": self._steps, "return": round(self._return, 4), "reset_ms": round(self._reset_ms, 1),
            "step_ms": round(step_ms, 1), "burned_ha": round(float(info["burned_ha"]), 2),
            "value_lost": round(float(info["value_lost"]), 1), "crown_cells": int(info.get("crown_cells", 0)),
            "intensity_max_kW_m": round(float(info.get("fireline_intensity_max_kW_m") or 0.0)),
            "crews_caught": int(info.get("crews_caught", 0)), "flight_min": round(float(info["flight_min"]), 1),
            "water_L": round(float(info["water_used_L"])), "crew_min": round(float(info["crew_min"]), 1),
            "order_change_rate": round(change_rate, 4), "status_share": statuses,
            "mask_share": round(self._mask_share, 3), "start_hour": sc.start_hour, "fleet": info.get("fleet"),
            "terms": {k: round(v, 4) for k, v in self._terms.items()},
        }  # fmt: skip
        if self._episodes % int(self._cfg["episode_every"]) == 0:
            shift = f", shift at {sc.wind_shift['t_min']} min" if sc.wind_shift else ""
            finals = ", ".join(f"{u['id']} {u['status']}" for u in info.get("units", []))
            terms = ", ".join(f"{k} {v:+.2f}" for k, v in self._terms.items())
            hours = self._steps * 5 / 60
            _log("ARENA", "episode_end",
                f"episode {self._episodes} ended: {ending} after {self._steps} decisions ({hours:.1f} h of fire), "
                f"return {self._return:+.2f}", **summary)  # fmt: skip
            _log("ATLAS", "episode_map",
                f"  tile {sc.tile_id}, rotation {sc.k_rot90 * 90} deg{', flipped' if sc.flip else ''}, "
                f"window origin {tuple(sc.window_origin)}, ignition {sc.ignitions[0]}")  # fmt: skip
            _log("ARENA", "episode_scenario",
                f"  start {sc.start_hour:05.2f} h, wind {sc.wind_speed_mps:.1f} m/s from {sc.wind_from_deg:.0f} deg"
                f"{' (hot-dry)' if sc.hot_dry_wind else ''}{shift}, moisture {sc.moisture}, alarm {sc.alarm_delay_min:.0f} min; "
                f"reset {self._reset_ms:.0f} ms, step {step_ms:.0f} ms avg; reward terms {terms}")  # fmt: skip
            _log("EMBER", "episode_fire",
                f"  burned {info['burned_ha']:.1f} ha, value lost {info['value_lost']:.0f}, crown cells {summary['crown_cells']}, "
                f"peak intensity {summary['intensity_max_kW_m']} kW/m, flame {float(info.get('flame_length_max_m') or 0):.1f} m, "
                f"burning at cutoff {float(info.get('burning_at_cutoff_ha', 0.0)):.1f} ha")  # fmt: skip
            _log("VANGUARD", "episode_units",
                f"  fleet {info.get('fleet') or fleet}; crews caught {summary['crews_caught']}; heli flight "
                f"{summary['flight_min']:.0f} min; water {summary['water_L']:,} L; crew busy {summary['crew_min']:.0f} min; "
                f"order changes {self._changes} ({change_rate:.1%} of unit-decisions)")  # fmt: skip
            log_statuses = "; ".join(f"{t}: " + ", ".join(f"{s} {v:.0%}" for s, v in mix.items())
                                     for t, mix in statuses.items())  # fmt: skip
            _log(
                "VANGUARD",
                "episode_statuses",
                f"  time in each status: {log_statuses}",
                status_share=statuses,
            )
            _log("VANGUARD", "episode_final_units", f"  final: {finals}", logging.DEBUG)
            _log(
                "PACT",
                "episode_mask",
                f"  mask allowed {self._mask_share:.0%} of the {self.env.action_masks().size} logits at reset",
            )
        return summary


# ---------------------------------------------------------------- in the learner: rollouts, updates, checkpoints


class _RunLogCallback(BaseCallback):
    """Per PPO rollout: progress, speed, ETA, and what the components did in the episodes that just finished."""

    def __init__(self, stage: str, run_total: int, clock, deadline: float, checkpoint_dir: Path):
        """clock: the run's `_RunClock` (D229): elapsed time, speed, ETA and the deadline leave paused time out.
        deadline: the budget in seconds of that clock (inf = no deadline)."""
        super().__init__()
        self._stage, self._run_total, self._clock, self._deadline = stage, run_total, clock, deadline
        self._checkpoint_dir = checkpoint_dir
        self._known: set[str] = set()
        self._episodes: list[dict] = []
        self._rollouts, self._t_last, self._n_last = 0, clock.active_s(), 0

    def _on_training_start(self) -> None:
        self._t_last, self._n_last = self._clock.active_s(), self.model.num_timesteps

    def _on_step(self) -> bool:
        for info in self.locals.get("infos", []):
            if "episode_log" in info:
                self._episodes.append(info["episode_log"])
        return True

    def _on_rollout_end(self) -> None:
        self._rollouts += 1
        now, done = self._clock.active_s(fresh=True), self.model.num_timesteps
        speed = (done - self._n_last) / max(now - self._t_last, 1e-9)
        self._t_last, self._n_last = now, done
        elapsed = now / 3600
        left = max(self._run_total - done, 0)
        eta = left / speed / 3600 if speed > 0 else float("inf")
        to_deadline = (self._deadline - now) / 3600 if np.isfinite(self._deadline) else float("inf")
        _log("COMMANDER", "rollout",
            f"rollout {self._rollouts} of stage {self._stage}: {done:,} / {self._run_total:,} decisions "
            f"({100 * done / max(self._run_total, 1):.2f} %), {speed:.0f} decisions/s, elapsed {elapsed:.2f} h, "
            f"ETA {eta:.1f} h, deadline in {to_deadline:.1f} h",
            decisions=done, planned=self._run_total, decisions_per_s=round(speed, 1), elapsed_h=round(elapsed, 3),
            eta_h=round(eta, 2), deadline_h=round(to_deadline, 2),
            paused_h=round(self._clock.paused_s() / 3600, 3))  # fmt: skip
        eps, self._episodes = self._episodes, []
        if eps:
            self._log_episodes(eps)
        self._log_machine()
        self._log_checkpoints()

    def _log_episodes(self, eps: list[dict]) -> None:
        def mean(key: str) -> float:
            return float(np.mean([e[key] for e in eps]))

        endings = Counter(e["ending"] for e in eps)
        mix: dict[str, dict[str, list[float]]] = defaultdict(lambda: defaultdict(list))
        for e in eps:
            for unit_type, shares in e["status_share"].items():
                for status, share in shares.items():
                    mix[unit_type][status].append(share)
        work = {
            t: {
                s: round(float(np.sum(v)) / len(eps), 2)
                for s, v in sorted(m.items(), key=lambda kv: -sum(kv[1]))[:3]
            }
            for t, m in mix.items()
        }  # top 3 statuses per unit type, averaged over the episodes
        terms = {k: round(float(np.mean([e["terms"].get(k, 0.0) for e in eps])), 3) for k in eps[0]["terms"]}
        _log("ARENA", "rollout_episodes",
            f"  {len(eps)} episodes finished: mean {mean('decisions'):.0f} decisions, return {mean('return'):+.2f} "
            f"(env units); endings {dict(endings)}; reset {mean('reset_ms'):.0f} ms, step {mean('step_ms'):.0f} ms; "
            f"reward terms {terms}",
            episodes=len(eps), endings=dict(endings), mean_return=round(mean("return"), 3),
            mean_decisions=round(mean("decisions"), 1), reset_ms=round(mean("reset_ms"), 1),
            step_ms=round(mean("step_ms"), 1), terms=terms)  # fmt: skip
        _log("EMBER", "rollout_fire",
            f"  burned {mean('burned_ha'):.1f} ha mean (max {max(e['burned_ha'] for e in eps):.0f}), value lost "
            f"{mean('value_lost'):.0f} mean, crown fire in {sum(e['crown_cells'] > 0 for e in eps)} episodes",
            burned_ha=round(mean("burned_ha"), 2), value_lost=round(mean("value_lost"), 1))  # fmt: skip
        _log("VANGUARD", "rollout_units",
            f"  crews caught {mean('crews_caught'):.2f}/episode, heli flight {mean('flight_min'):.0f} min, water "
            f"{mean('water_L'):,.0f} L, order changes {mean('order_change_rate'):.1%} of unit-decisions, "
            f"main statuses {work}",
            crews_caught=round(mean("crews_caught"), 3), flight_min=round(mean("flight_min"), 1),
            order_change_rate=round(mean("order_change_rate"), 4), status_share=work)  # fmt: skip
        _log("ATLAS", "rollout_tiles", f"  {len({e['tile'] for e in eps})} distinct tiles, "
            f"{sum(e['start_hour'] >= 18 or e['start_hour'] < 6 for e in eps)} of {len(eps)} episodes started at night",
            tiles=sorted({e["tile"] for e in eps}))  # fmt: skip
        self.logger.record("rollout/order_change_rate", mean("order_change_rate"))
        self.logger.record("rollout/env_step_ms", mean("step_ms"))
        self.logger.record("rollout/env_reset_ms", mean("reset_ms"))

    def _log_machine(self) -> None:
        import torch

        parts, fields = [], {}
        ram = _ram_used()
        if ram:
            parts.append(f"RAM {ram[0]:.1f} / {ram[1]:.1f} GB")
            fields["ram_used_gb"] = round(ram[0], 2)
        if torch.cuda.is_available():
            gpu = torch.cuda.max_memory_allocated() / 2**30
            parts.append(f"GPU peak {gpu:.2f} GB")
            fields["gpu_peak_gb"] = round(gpu, 3)
        keep = getattr(self.model.policy, "_keep_weight", None)
        if keep is not None:
            w = keep.detach().cpu().numpy()
            parts.append(f"keep-order bonus mean {w.mean():.2f} (min {w.min():.2f}, max {w.max():.2f})")
            fields["keep_weight_mean"] = round(float(w.mean()), 3)
            self.logger.record("train/keep_weight_mean", float(w.mean()))
        _log("AFTERBURNER", "machine", "  " + "; ".join(parts), **fields)

    def _log_checkpoints(self) -> None:
        if not self._checkpoint_dir.exists():
            return
        for path in sorted(self._checkpoint_dir.glob("*.zip")):
            if path.name not in self._known:
                self._known.add(path.name)
                _log("LOGBOOK", "checkpoint", f"  checkpoint saved: checkpoints/{path.name}", path=path.name)


class _LogWriter(KVWriter):
    """SB3 logger output that turns each dump (rollout/, time/, train/ values) into one COMMANDER line.

    SB3 dumps before each update, so its train/ values describe the PREVIOUS update; `epochs run` says how many of the
    planned passes that update made before target_kl stopped it."""

    def __init__(self, n_epochs: int):
        self._n_epochs, self._updates_last = n_epochs, None

    def write(self, key_values: dict, key_excluded: dict, step: int = 0) -> None:
        if "train/approx_kl" not in key_values:
            return  # the first dump of a learn() call has no update yet
        updates = key_values.get("train/n_updates")
        ran = None if self._updates_last is None or updates is None else updates - self._updates_last
        self._updates_last = updates

        def get(key: str) -> float:
            return float(key_values.get(key, float("nan")))

        _log("COMMANDER", "ppo_update",
            f"  last update: approx_kl {get('train/approx_kl'):.4f}, clip fraction {get('train/clip_fraction'):.3f}, "
            f"entropy {get('train/entropy_loss'):.2f}, policy loss {get('train/policy_gradient_loss'):+.4f}, "
            f"value loss {get('train/value_loss'):.4f}, explained variance {get('train/explained_variance'):.3f}, "
            f"lr {get('train/learning_rate'):.2e}, epochs run {ran if ran is not None else '?'}/{self._n_epochs}; "
            f"ep_rew_mean {get('rollout/ep_rew_mean'):+.2f}, fps {get('time/fps'):.0f}",
            step=step, **{k.replace("/", "_"): v for k, v in key_values.items() if isinstance(v, (int, float))})  # fmt: skip

    def close(self) -> None:
        pass
