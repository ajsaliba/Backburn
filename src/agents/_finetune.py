"""Fine-tune mode with crash safety (D230, D235): continue PPO from a saved model, anchored to a chosen policy.

    uv run python scripts/train_commander.py --finetune R1 --supervise            # one variant, restarted on a crash
    uv run python scripts/train_commander.py --finetune R1 --start <zip> --anchor <zip|start> --supervise

What it does (settings: configs/training.yaml `finetune`, one `variants` entry on top):
- **Start**: a saved model (default `full_3366240` of the 72 h run). Network, PPO settings, the stage's env settings
  and the reward scale come from the SOURCE run's own config.yaml / reward_scale.json, so the fine-tune sees exactly
  the reward and observations the model was trained on (the reward scale is checked again at every restart).
- **Anchor**: β · KL(π_θ ‖ π_anchor) with a CONSTANT β (`_BCAnchoredPPO`, D226 / D235); π_anchor = a frozen copy of the
  start model (`anchor: start`) or another model of the same network (e.g. a better clone). Saved once as
  anchor_policy.pt (it is not in model.zip), so a restart anchors to the same weights.
- **Constant** learning rate and entropy bonus (no decay: the 72 h run froze when both had decayed, D230).
- **Checkpoints every `checkpoint_minutes`** of active time (pauses left out, D229), at the start of a rollout (right
  after an update, so the weights and the decision count match): ft_<decisions>.zip written under a temporary name
  and renamed, then resume.json (temporary name + rename) names it. Nothing is ever deleted.
- **Resume**: the child (`--finetune-child <run>`) starts fresh when resume.json is missing, else loads the checkpoint
  it names (weights + Adam state + decision count), the anchor from anchor_policy.pt, and plays the remaining
  decisions. Env seeds change with every attempt (seed + 1000 × attempt), so a restart does not replay the same fires.
- **Supervisor** (`--supervise`): runs the child as its own process; exit 0 with done.json = finished; any other exit
  (e.g. 0xC0000005, the intermittent access violation in FireGrid._spotting) = crash: logged in restarts.json, then
  after `wait_s` the child is started again and resumes. It gives up after `max_restarts` restarts, or when two
  crashes come within `crash_window_min` minutes (a crash loop is a bug, not bad luck). Ctrl+C stops everything.
- **After a reboot** (D237): `--finetune-resume <run>` runs the supervisor again on the same folder (restarts.json kept).
- **Time limit** (D237): `max_hours` of active time over all attempts, or `decisions`, whichever comes first.
- **Learner device** (D240): `learner_device` cpu | cuda | auto (auto = the source run's `env.device`). The simulator
  workers always run on the CPU; only the network (rollout forward passes + PPO updates) moves. After an attempt on
  CUDA that did not finish (crash, or cut off by a reboot / bluescreen), every later attempt of the run uses the CPU,
  started with CUDA_VISIBLE_DEVICES=-1 (the laptop GPU bluescreened under PPO). restarts.json records each attempt's
  device.
Private module of COMMANDER: no public name (D169).
"""

from __future__ import annotations

import copy
import hashlib
import json
import os
import subprocess
import sys
import time
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[2]


def _atomic_write_text(path: Path, text: str) -> None:
    """Write `path` via a temporary file + rename, so a crash never leaves it half-written.

    The bytes are forced to disk (fsync) before the rename: after a bluescreen, Windows may otherwise keep the rename
    but lose the not-yet-flushed contents."""
    tmp = path.with_name(path.name + ".tmp")
    with open(tmp, "w", encoding="utf-8") as fh:
        fh.write(text)
        fh.flush()
        os.fsync(fh.fileno())
    os.replace(tmp, path)


def _fsync_file(path: Path) -> None:
    """Force a file someone else wrote (model.save) to disk before it is renamed."""
    with open(path, "r+b") as fh:
        os.fsync(fh.fileno())


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def _abs(path: str) -> Path:
    p = Path(path)
    return p if p.is_absolute() else _ROOT / p


def _settings(variant: str, smoke: bool, start: str | None, anchor: str | None) -> dict:
    """configs/training.yaml `finetune` + the variant (+ `smoke` sizes), with paths resolved."""
    from src.config import read_config_file

    ft = read_config_file("training")["finetune"]
    if variant not in ft["variants"]:
        raise ValueError(f"unknown fine-tune variant {variant!r}: {sorted(ft['variants'])}")
    out = {k: v for k, v in ft.items() if k not in ("variants", "smoke")}
    out.update(ft["variants"][variant], variant=variant)
    if smoke:
        out.update(ft["smoke"], smoke=True)
    out["start"] = str(_abs(start or out["start"]))
    anchor = anchor or out["anchor"]
    out["anchor"] = "start" if anchor == "start" else str(_abs(anchor))
    out["source_run"] = str(_abs(out["source_run"]))
    return out


def _prepare(variant: str, smoke: bool = False, start: str | None = None, anchor: str | None = None,
             name: str | None = None, overrides: dict | None = None) -> Path:  # fmt: skip
    """Create the run folder (config, seed, commit, sim, finetune.json); checks the simulator and the reward scale.

    `name` (run folder name after the stamp, default finetune_<variant>) and `overrides` (settings on top of the
    variant, e.g. max_hours / seed for one stage of a chain, D239) are for callers that run several stages."""
    import yaml

    from src.config import load_config
    from src.experiments import new_run_dir

    s = _settings(variant, smoke, start, anchor)
    s.update(overrides or {})
    src = Path(s["source_run"])
    src_cfg = yaml.safe_load((src / "config.yaml").read_text(encoding="utf-8"))
    cfg = load_config()
    s["reward_scale"] = json.loads((src / "reward_scale.json").read_text(encoding="utf-8"))["reward_scale"]
    s["start_sha256"] = _sha256(Path(s["start"]))
    if s["anchor"] != "start":
        s["anchor_sha256"] = _sha256(Path(s["anchor"]))
    cfg["training"] = src_cfg["training"]  # the source run's network / PPO / stage settings
    cfg["finetune"] = s
    run_dir = new_run_dir(name or f"finetune_{variant}" + ("_smoke" if smoke else ""), cfg, int(s["seed"]))
    want, got = (_hash_of(src / "sim.txt"), _hash_of(run_dir / "sim.txt"))
    if (
        want != got
    ):  # new_run_dir wrote this simulator's hash; the model must be fine-tuned on its own simulator
        _atomic_write_text(
            run_dir / "ABORTED.txt", f"simulator config {got} differs from the source run's {want}."
        )
        raise ValueError(
            f"simulator config {got} differs from the source run's {want} ({run_dir.name} aborted)"
        )
    _atomic_write_text(run_dir / "finetune.json", json.dumps(s, indent=1))
    # Same contract, reward scheme and spaces as the source run: the loader checks this file (D223).
    _atomic_write_text(run_dir / "model_meta.json", (src / "model_meta.json").read_text(encoding="utf-8"))
    return run_dir


def _hash_of(sim_txt: Path) -> str:
    """config_hash from a run folder's sim.txt."""
    return sim_txt.read_text(encoding="utf-8").split("config_hash:")[1].split()[0]


class _Ckpt:
    """Checkpoint every `minutes` of active time, at the start of a rollout (weights and decision count match)."""

    def __new__(cls, *args, **kwargs):  # built lazily so this module imports without stable-baselines3
        from stable_baselines3.common.callbacks import BaseCallback

        class _TimedCheckpoint(BaseCallback):
            def __init__(self, run_dir: Path, minutes: float, clock, offset_s: float = 0.0):
                super().__init__()
                self._dir, self._every, self._clock = run_dir, float(minutes) * 60.0, clock
                self._offset = float(
                    offset_s
                )  # active seconds of earlier attempts (the time limit spans restarts)
                self._last = clock.active_s()
                self.saved: list[str] = []

            def _on_step(self) -> bool:
                return True

            def _on_rollout_start(self) -> None:
                if self._clock.active_s() - self._last >= self._every:
                    self._save()

            def _save(self) -> None:
                from src.agents import _runlog

                n = int(self.model.num_timesteps)
                name = f"ft_{n}.zip"
                folder = self._dir / "checkpoints"
                folder.mkdir(exist_ok=True)
                tmp = folder / f"ft_{n}.tmp.zip"
                self.model.save(tmp)
                _fsync_file(tmp)
                os.replace(tmp, folder / name)
                _atomic_write_text(self._dir / "resume.json", json.dumps(
                    {"checkpoint": f"checkpoints/{name}", "num_timesteps": n, "saved_at": time.strftime("%Y-%m-%d %H:%M:%S"),
                     "active_s": round(self._offset + self._clock.active_s(), 1)}, indent=1))  # fmt: skip
                self._last = self._clock.active_s()
                self.saved.append(name)
                _runlog._log(
                    "LOGBOOK", "checkpoint", f"fine-tune checkpoint {name} ({n:,} decisions)", decisions=n
                )

        return _TimedCheckpoint(*args, **kwargs)


class _TimeLimit:
    """Stop the training once `max_s` active seconds have passed in all attempts together (None = no limit)."""

    def __new__(cls, *args, **kwargs):  # built lazily so this module imports without stable-baselines3
        from stable_baselines3.common.callbacks import BaseCallback

        class _Limit(BaseCallback):
            def __init__(self, max_s: float | None, clock, offset_s: float):
                super().__init__()
                self._max, self._clock, self._offset = max_s, clock, float(offset_s)
                self.hit = False

            def _on_step(self) -> bool:
                if self._max is not None and self._offset + self._clock.active_s() >= self._max:
                    self.hit = True
                    return False  # SB3 drops the unfinished rollout and leaves learn()
                return True

        return _Limit(*args, **kwargs)


def _checkpoints_newest_first(run_dir: Path, named: str | None) -> list[Path]:
    """The checkpoint resume.json names first, then every other ft_<n>.zip from the newest down (fallbacks)."""
    found = sorted((run_dir / "checkpoints").glob("ft_*.zip"), key=lambda p: -_decisions_of(p))
    found = [p for p in found if not p.name.endswith(".tmp.zip") and _decisions_of(p) >= 0]
    first = [run_dir / named] if named and (run_dir / named).exists() else []
    return first + [p for p in found if not first or p != first[0]]


def _decisions_of(path: Path) -> int:
    """n of ft_<n>.zip, or -1 for any other name."""
    stem = path.name[len("ft_") : -len(".zip")]
    return int(stem) if stem.isdigit() else -1


def _load(path: Path, venv, s: dict, src_tcfg: dict):
    """A saved model on `venv` with the fine-tune's constant settings (and the smoke sizes), on the learner device."""
    from src.agents._bc_kl import _BCAnchoredPPO

    custom = {"learning_rate": float(s["learning_rate"]), "ent_coef": float(s["ent_coef"]),
              "tensorboard_log": str(Path(s["_run_dir"]) / "tb"),
              "n_steps": int(s.get("n_steps", src_tcfg["ppo"]["n_steps"])),
              "batch_size": int(s.get("batch_size", src_tcfg["ppo"]["batch_size"]))}  # fmt: skip
    device = s.get("_device") or src_tcfg["env"]["device"]
    return _BCAnchoredPPO.load(path, env=venv, device=device, custom_objects=custom)


def _anchor(model, s: dict, run_dir: Path, src_tcfg: dict, venv) -> None:
    """Constant-β anchor: the start model, another model, or (on resume) the saved anchor_policy.pt."""
    import torch

    saved = run_dir / "anchor_policy.pt"
    if saved.exists():
        ref = copy.deepcopy(model.policy)
        ref.load_state_dict(torch.load(saved, map_location=model.device))
        model._set_bc_anchor(float(s["bc_kl_coef"]), -1, reference=ref)
        return
    if s["anchor"] == "start":
        model._set_bc_anchor(float(s["bc_kl_coef"]), -1)
    else:
        other = _load(Path(s["anchor"]), venv, s, src_tcfg)
        model._set_bc_anchor(float(s["bc_kl_coef"]), -1, reference=other.policy)
    tmp = saved.with_name(saved.name + ".tmp")
    torch.save(model._bc_ref.state_dict(), tmp)
    os.replace(tmp, saved)


def _child(run_dir: Path) -> None:
    """The training process: fresh start or resume from resume.json (see the module docstring)."""
    import yaml
    from stable_baselines3.common.callbacks import CallbackList

    from src.agents import _runlog
    from src.agents import train as T
    from src.agents._clock import _RunClock
    from src.parallel import single_threaded_workers

    s = json.loads((run_dir / "finetune.json").read_text(encoding="utf-8"))
    s["_run_dir"] = str(run_dir)
    src = Path(s["source_run"])
    src_tcfg = yaml.safe_load((src / "config.yaml").read_text(encoding="utf-8"))["training"]
    scale = json.loads((src / "reward_scale.json").read_text(encoding="utf-8"))["reward_scale"]
    if scale != s["reward_scale"]:
        raise ValueError(
            f"reward scale changed: {scale} vs {s['reward_scale']} at the start of this fine-tune"
        )
    resume = (
        json.loads((run_dir / "resume.json").read_text(encoding="utf-8"))
        if (run_dir / "resume.json").exists()
        else None
    )
    attempts = json.loads((run_dir / "restarts.json").read_text(encoding="utf-8"))["attempts"] if (
        run_dir / "restarts.json").exists() else []  # fmt: skip
    attempt = len(attempts) or 1
    # D240: the supervisor chose this attempt's device (CPU after a CUDA attempt that did not finish)
    s["_device"] = (attempts[-1].get("device") if attempts else None) or _wanted_device(s, src_tcfg)
    log_cfg = src_tcfg["logging"]
    _runlog._setup(run_dir / "logs", "train", log_cfg, "main", console=True)
    _runlog._set_stage(f"finetune_{s['variant']}")
    single_threaded_workers()
    stage = next(st for st in src_tcfg["curriculum"] if st["name"] == s["stage"])
    seed = int(s["seed"]) + 1000 * (attempt - 1)
    venv = T._make_venv(stage["env_overrides"], int(s["n_envs"]), src_tcfg["env"]["map_source"], seed, scale, log_cfg,
                        run_dir / "logs", stage["name"])  # fmt: skip
    model, path, active_before = None, Path(s["start"]), 0.0
    if resume:
        # The newest checkpoint first; if a machine crash left it unreadable, the one before it (nothing is deleted).
        for path in _checkpoints_newest_first(run_dir, resume["checkpoint"]):
            try:
                model = _load(path, venv, s, src_tcfg)
                break
            except Exception as err:  # a damaged zip: say so and fall back
                _runlog._log(
                    "COMMANDER",
                    "checkpoint_unreadable",
                    f"cannot load {path.name} ({err!r}); trying an older one",
                )
        if model is None:
            raise RuntimeError(f"no readable checkpoint in {run_dir / 'checkpoints'}")
        n_named = int(resume["num_timesteps"])
        # active time of earlier attempts (for the time limit); estimated in proportion when an older one is used
        active_before = float(resume["active_s"]) * (int(model.num_timesteps) / n_named if n_named else 1.0)
    else:
        if _sha256(path) != s["start_sha256"]:
            raise ValueError(f"{path} changed since the fine-tune was prepared")
        model = _load(path, venv, s, src_tcfg)
    _anchor(model, s, run_dir, src_tcfg, venv)
    if not resume:
        model.num_timesteps = 0  # the fine-tune counts its own decisions
    done_before = int(model.num_timesteps)
    total = int(s["decisions"])
    max_s = float(s["max_hours"]) * 3600.0 if s.get("max_hours") else None
    _runlog._log("COMMANDER", "finetune_start",
                 f"fine-tune {s['variant']} attempt {attempt}: {'resume from checkpoints/' + path.name if resume else 'start ' + path.name}, "
                 f"anchor {Path(s['anchor']).name if s['anchor'] != 'start' else 'start model'} β {s['bc_kl_coef']}, lr {s['learning_rate']}, "
                 f"ent {s['ent_coef']}, stage {s['stage']}, learner on {model.device}, {done_before:,} / {total:,} decisions done, "
                 f"{active_before / 3600:.2f} / {s.get('max_hours') or 'no limit'} h done, seed {seed}",
                 attempt=attempt, done=done_before, total=total)  # fmt: skip
    # Pause handling (D229) belongs to THIS run on this machine, not to the model: today's configs/training.yaml (the
    # source run may predate the pause clock and have no such keys).
    from src.config import read_config_file

    budget = read_config_file("training")["budget"]
    clock = _RunClock(float(budget["pause_recheck_s"]))
    clock.attach(run_dir / budget["pause_file"])
    ecfg = {**src_tcfg["evaluation"], **s.get("evaluation", {})}
    evaluator = (
        T._ValEval(ecfg, run_dir, src_tcfg["env"]["map_source"], int(s["seed"]))
        if ecfg.get("enabled")
        else None
    )
    if evaluator is not None:
        evaluator._next = (done_before // evaluator._every + 1) * evaluator._every
    ckpt = _Ckpt(run_dir, float(s["checkpoint_minutes"]), clock, active_before)
    limit = _TimeLimit(max_s, clock, active_before)
    audit = T._MaskAudit()
    deadline = max_s - active_before if max_s is not None else float("inf")  # seconds of THIS attempt's clock
    callbacks = [ckpt, limit, audit, T._EpisodeStats(), *([evaluator] if evaluator else []),
                 T._Health(src_tcfg["health"], model.target_kl, run_dir, evaluator),
                 _runlog._RunLogCallback(stage["name"], total, clock, deadline, run_dir / "checkpoints")]  # fmt: skip
    model.set_logger(T._stage_logger(run_dir, f"finetune_{s['variant']}", model.n_epochs))
    if done_before < total and (max_s is None or active_before < max_s):
        model.learn(total - done_before, callback=CallbackList(callbacks), reset_num_timesteps=False,
                    tb_log_name=f"finetune_{s['variant']}")  # fmt: skip
    venv.close()
    tmp = run_dir / "model.tmp.zip"
    model.save(tmp)
    _fsync_file(tmp)
    os.replace(tmp, run_dir / "model.zip")
    stopped = "time limit" if limit.hit or (max_s is not None and active_before >= max_s) else "decisions"
    _atomic_write_text(run_dir / "done.json", json.dumps(
        {"decisions": int(model.num_timesteps), "model": "model.zip", "stopped_by": stopped,
         "active_h": round((active_before + clock.active_s()) / 3600, 3), "masked_actions_taken": audit.violations,
         "actions_checked": audit.checked, "checkpoints_this_attempt": ckpt.saved, "attempt": attempt,
         "learner_device": str(model.device),
         "finished_at": time.strftime("%Y-%m-%d %H:%M:%S")}, indent=1))  # fmt: skip
    _runlog._log(
        "LOGBOOK",
        "model_saved",
        f"fine-tune done: {run_dir.name}/model.zip ({model.num_timesteps:,} decisions)",
    )


def _wanted_device(s: dict, src_tcfg: dict) -> str:
    """The learner device the settings ask for: `learner_device`, or the source run's `env.device` when auto/absent."""
    want = str(s.get("learner_device", "auto"))
    return src_tcfg["env"]["device"] if want == "auto" else want


def _attempt_device(attempts: list[dict], wanted: str) -> str:
    """D240: the device of the next attempt. CUDA only while no earlier CUDA attempt ended without finishing
    (crashed, or "interrupted": cut off by a reboot or a bluescreen); after one, CPU for the rest of the run (pure)."""
    if wanted != "cuda":
        return wanted
    for a in attempts:
        if a.get("device") == "cuda" and not str(a.get("outcome", "")).startswith("finished"):
            return "cpu"
    return "cuda"


def _finished_by(run_dir: Path, attempt: int) -> bool:
    """True when this attempt wrote done.json (its last act), whatever the exit code."""
    done = run_dir / "done.json"
    if not done.exists():
        return False
    try:
        return int(json.loads(done.read_text(encoding="utf-8")).get("attempt", -1)) == attempt
    except (ValueError, OSError):
        return False


def _continue_log(run_dir: Path) -> dict:
    """restarts.json as it stands (a new one for a new run). An attempt with no end was cut off with its supervisor
    (machine crash, reboot, killed window): it is marked so, and the new session appends after it."""
    path = run_dir / "restarts.json"
    if not path.exists():
        return {"run": run_dir.name, "attempts": [], "gave_up": None}
    log = json.loads(path.read_text(encoding="utf-8"))
    for a in log["attempts"]:
        if "outcome" not in a:
            a["outcome"] = (
                "interrupted (no end recorded: machine stopped, rebooted or the supervisor was killed)"
            )
    log["gave_up"] = None  # a human restarted it on purpose
    return log


def _give_up(crash_ends: list[float], restarts: int, sup: dict) -> str | None:
    """Why the supervisor stops restarting, or None (pure: tested without processes)."""
    if restarts >= int(sup["max_restarts"]):
        return f"{restarts} restarts already (max_restarts {sup['max_restarts']})"
    if len(crash_ends) >= 2 and crash_ends[-1] - crash_ends[-2] < float(sup["crash_window_min"]) * 60.0:
        return f"two crashes within {sup['crash_window_min']} min: a crash loop, not bad luck"
    return None


def _source_training(s: dict) -> dict:
    """The source run's `training` settings (its config.yaml)."""
    import yaml

    path = Path(s["source_run"]) / "config.yaml"
    return yaml.safe_load(path.read_text(encoding="utf-8"))["training"]


def _supervise(run_dir: Path) -> int:
    """Run the child until it finishes; restart it after a crash (module docstring). Returns the final exit code."""
    s = json.loads((run_dir / "finetune.json").read_text(encoding="utf-8"))
    sup = s["supervisor"]
    log = _continue_log(run_dir)
    if (run_dir / "done.json").exists():
        print(f"[supervisor] {run_dir.name}: already finished (done.json); nothing to do", flush=True)
        return 0
    first = len(
        log["attempts"]
    )  # attempts of earlier sessions (before a reboot) do not count towards max_restarts
    crash_ends: list[float] = []
    script = _ROOT / "scripts" / "train_commander.py"
    wanted = _wanted_device(s, _source_training(s))
    while True:
        device = _attempt_device(log["attempts"], wanted)  # D240: CPU after a CUDA attempt that did not finish
        attempt = {"attempt": len(log["attempts"]) + 1, "started": time.strftime("%Y-%m-%d %H:%M:%S"),
                   "device": device}  # fmt: skip
        log["attempts"].append(attempt)
        _atomic_write_text(run_dir / "restarts.json", json.dumps(log, indent=1))
        env = dict(os.environ)
        if device == "cpu":
            env["CUDA_VISIBLE_DEVICES"] = "-1"  # no CUDA context at all in a CPU attempt
        try:
            code = subprocess.call(
                [sys.executable, str(script), "--finetune-child", str(run_dir)], cwd=str(_ROOT), env=env
            )
        except KeyboardInterrupt:
            attempt.update(
                ended=time.strftime("%Y-%m-%d %H:%M:%S"), exit_code=None, outcome="stopped (Ctrl+C)"
            )
            _atomic_write_text(run_dir / "restarts.json", json.dumps(log, indent=1))
            return 130
        resume = run_dir / "resume.json"
        attempt.update(ended=time.strftime("%Y-%m-%d %H:%M:%S"), exit_code=code, exit_hex=f"0x{code & 0xFFFFFFFF:08X}",
                       last_checkpoint=json.loads(resume.read_text(encoding="utf-8")) if resume.exists() else None)  # fmt: skip
        if _finished_by(run_dir, attempt["attempt"]):
            # done.json is written last, after model.zip, so the work is complete even when the process then dies
            # while shutting down (seen on Windows: 0xC0000005 after done.json, crash test 2026-12-05). Restarting
            # would only redo the last rollout and overwrite model.zip.
            attempt["outcome"] = (
                "finished" if code == 0 else f"finished (exit {attempt['exit_hex']} after done.json)"
            )
            _atomic_write_text(run_dir / "restarts.json", json.dumps(log, indent=1))
            return 0
        attempt["outcome"] = "crashed"
        crash_ends.append(time.monotonic())
        reason = _give_up(crash_ends, len(log["attempts"]) - first - 1, sup)
        if reason:
            log["gave_up"] = reason
            _atomic_write_text(run_dir / "restarts.json", json.dumps(log, indent=1))
            print(f"[supervisor] {run_dir.name}: giving up: {reason}", flush=True)
            return code or 1
        _atomic_write_text(run_dir / "restarts.json", json.dumps(log, indent=1))
        print(f"[supervisor] {run_dir.name}: child exited {attempt['exit_hex']}; restarting from the last checkpoint "
              f"in {sup['wait_s']} s", flush=True)  # fmt: skip
        try:
            time.sleep(float(sup["wait_s"]))
        except KeyboardInterrupt:
            return 130
