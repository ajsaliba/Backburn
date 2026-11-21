"""Train the commander: behaviour cloning from a rule, then MaskablePPO through a curriculum (PROJECT.md §6, D207).

    run = train(seed=0)                      # or: uv run python scripts/train_commander.py --seed 0
    → experiments/<stamp>_commander/{config.yaml, seed.txt, commit.txt, sim.txt,      (LOGBOOK, hard rule 3)
                                      bc.json, stages.json, training_check.json, model.zip, checkpoints/, tb/}

The pieces and why:
- Learner: MaskablePPO (sb3-contrib). The state is continuous and huge, so π(a|s) and V(s) are neural networks; the
  action is 26 discrete choices (sector, mode per unit slot), so the policy is 26 categoricals with the env's action
  mask applied (impossible orders get probability 0). DQN would need a value per JOINT action (~10^29); SAC/DDPG are
  for continuous actions.
- Network: `SectorCNN` (src/agents/network.py), one cell per sector.
- Reward: the env's own (configs/reward.yaml): training optimises exactly what the evaluation reports. The learner
  sees it times ONE positive constant (`ppo.reward_scale`, D208): same best policy (a positive scale changes no
  ranking), but the critic's targets are ~±1 instead of −49…0. Logged rewards stay in env units.
- Actor and critic each have their own SectorCNN (`network.share_features_extractor: false`, D208): with one shared
  CNN the critic's gradient on it was ~1,000× the actor's, so the critic decided what the features meant.
- Hidden layers of both heads use ReLU (`network.activation_fn`, D208): SB3's default tanh saturated on SectorCNN's
  unbounded features and stopped the actor's gradient before the CNN.
- Warm start: `bc.collect_demonstrations` + `bc.clone` on the first stage's envs.
- Curriculum: configs/training.yaml `curriculum`, one fresh set of worker envs per stage (its `env_overrides`, checked
  against configs/*.yaml before anything starts: a misspelt key would otherwise change nothing, silently).
- Run length (D210): `budget.hours` (72) × 3600 × `budget.decisions_per_s` decisions, split by each stage's `share`;
  fixed numbers, so the run is reproducible. `budget.stop_at_hours` stops a slower machine on time and still saves.
  Episodes are drawn fresh at every reset from the 62 train tiles, so a run never runs out of them.
- Logs (D213): experiments/<run>/logs/ (train.log + one worker_<k>.log per simulator worker, each with a .jsonl
  twin): every line names the component it is about (src/agents/_runlog.py, configs/training.yaml `logging`).
- Learning rate: linear decay over the WHOLE run (all stages), from its start value to `ppo.lr_final_fraction` of it.
- Logging: TensorBoard gets SB3's ep_rew_mean / ep_len_mean plus the env's outcome terms per finished episode
  (rollout/ep_value_lost_mean, ep_escaped_mean, ep_crews_caught_mean, ...), so a changing reward can be explained.
- Workers: `single_threaded_workers()` before any process starts (16 GB Windows laptops, src/parallel.py); callers
  must run this under `if __name__ == "__main__":` (Windows starts workers by re-importing the script).
- Only split="train" tiles are opened. Evaluate the saved model with
  `uv run python -m src.eval.run_set --set val --policies nearest line_ahead ppo:<run>/model` (baselines next to it).
"""

from __future__ import annotations

import copy
import functools
import json
import logging
import os
import platform
import sys
import time
from pathlib import Path

import numpy as np
import torch
from sb3_contrib import MaskablePPO
from stable_baselines3.common.callbacks import BaseCallback, CallbackList, CheckpointCallback
from stable_baselines3.common.logger import HumanOutputFormat, Logger, TensorBoardOutputFormat
from stable_baselines3.common.vec_env import DummyVecEnv, SubprocVecEnv, VecEnv, VecEnvWrapper, VecMonitor

from src.agents import _runlog
from src.agents.bc import _fit, _split_holdout, collect_demonstrations
from src.agents.network import SectorCNN, _KeepOrderPolicy
from src.config import load_config, read_config_file
from src.contract import GAMMA
from src.env.wildfire_env import WildfireEnv
from src.experiments import new_run_dir
from src.parallel import single_threaded_workers
from src.policies import get_policy

# Cumulative env info read at the end of each episode (VecMonitor) and logged as rollout/ep_<key>_mean.
_EPISODE_INFO = ("value_lost", "burned_ha", "escaped", "crews_caught", "flight_min", "fire_out")


def _check_overrides(base: dict, overrides: dict, path: str = "") -> None:
    """Fail fast if a curriculum override names a key that configs/*.yaml does not have (a typo would be ignored)."""
    for key, value in overrides.items():
        where = f"{path}.{key}" if path else key
        if key not in base:
            raise KeyError(f"configs/training.yaml curriculum override '{where}' is not a config key")
        if isinstance(value, dict):
            if not isinstance(base[key], dict):
                raise KeyError(f"curriculum override '{where}' is a section, but the config value is not")
            _check_overrides(base[key], value, where)


class _RunLinearSchedule:
    """Learning rate decaying linearly over the whole run, not per stage (SB3's own progress restarts every learn()).

    SB3 calls it with `progress` = 1 - decisions_so_far / call_total (counted from 0 because the run never resets the
    counter); we decay from `start` to `start * final_fraction` at `run_total`. A plain class so model.zip pickles."""

    def __init__(self, start: float, final_fraction: float, call_total: int, run_total: int):
        self.start, self.final_fraction = start, final_fraction
        self.call_total, self.run_total = call_total, run_total

    def __call__(self, progress: float) -> float:
        done = (1.0 - progress) * self.call_total
        fraction_left = max(1.0 - done / self.run_total, 0.0)
        return self.start * (self.final_fraction + (1.0 - self.final_fraction) * fraction_left)


class _EpisodeStats(BaseCallback):
    """Log the mean outcome terms of the recent finished episodes (SB3 logs only reward and length by itself)."""

    def _on_step(self) -> bool:
        return True

    def _on_rollout_end(self) -> None:
        episodes = [info for info in self.model.ep_info_buffer if _EPISODE_INFO[0] in info]
        if not episodes:
            return
        for key in _EPISODE_INFO:
            self.logger.record(f"rollout/ep_{key}_mean", float(np.mean([float(e[key]) for e in episodes])))


def _make_env(
    env_overrides: dict, map_source: str, log_cfg: dict | None = None, log_dir: str | None = None,
    worker: str = "", stage: str = "",
) -> WildfireEnv:  # fmt: skip
    """One training env (module level so worker processes can pickle the recipe).

    With `log_cfg` the env is wrapped by `_runlog._LoggedEnv` (episode summaries per component); inside a worker
    process the worker's own log files <log_dir>/worker_<k>.log/.jsonl are opened first (D213)."""
    if log_cfg is not None and log_dir is not None and _runlog._in_worker_process():
        _runlog._setup(Path(log_dir), f"worker_{worker}", log_cfg, f"worker{worker}", console=False)
        _runlog._set_stage(stage)
    started = time.perf_counter()
    env = WildfireEnv(config_overrides=env_overrides, split="train", map_source=map_source)
    if log_cfg is None:
        return env
    _runlog._log("ARENA", "env_ready",
                 f"worker {worker}: env ready in {time.perf_counter() - started:.1f} s ({len(env.tiles)} train tiles "
                 f"loaded by ATLAS, window {env.observation_space['grid'].shape[1] * 2} cells)",
                 worker=worker, tiles=len(env.tiles))  # fmt: skip
    return _runlog._LoggedEnv(env, log_cfg, worker)


class _ScaleReward(VecEnvWrapper):
    """Multiply every reward by one positive constant before the learner sees it (`ppo.reward_scale`, D208).

    It sits OUTSIDE VecMonitor, so the logged episode rewards (ep_rew_mean) stay in env units, while PPO, its
    truncation bootstrap and the BC critic targets all work in the same scaled units."""

    def __init__(self, venv: VecEnv, scale: float):
        if scale <= 0:
            raise ValueError(
                f"ppo.reward_scale must be > 0 (a positive scale keeps the best policy), got {scale}"
            )
        super().__init__(venv)
        self._scale = scale

    def reset(self):
        return self.venv.reset()

    def step_wait(self):
        obs, rewards, dones, infos = self.venv.step_wait()
        return obs, rewards * self._scale, dones, infos


def _make_venv(
    env_overrides: dict, n_envs: int, map_source: str, seed: int, reward_scale: float = 1.0,
    log_cfg: dict | None = None, log_dir: Path | None = None, stage: str = "",
) -> VecEnv:  # fmt: skip
    """`n_envs` training envs: worker processes when n_envs > 1, in-process for one (tests, debugging).
    With `log_cfg` + `log_dir`, every env logs its episodes (D213)."""
    recipes = [
        functools.partial(_make_env, env_overrides, map_source, log_cfg, str(log_dir) if log_dir else None,
                          f"{i:02d}", stage)
        for i in range(n_envs)
    ]  # fmt: skip
    venv = SubprocVecEnv(recipes, start_method="spawn") if n_envs > 1 else DummyVecEnv(recipes)
    venv.seed(seed)
    return _ScaleReward(VecMonitor(venv, info_keywords=_EPISODE_INFO), reward_scale)


def _resolve_n_envs(env_cfg: dict) -> int:
    """`n_envs: auto` = logical CPUs minus `reserve_cpus` (the learner and the OS need some), capped at `max_envs`
    (each worker and its share of the rollout cost memory: 16 GB laptops), at least 1. A number is used as given."""
    if env_cfg["n_envs"] != "auto":
        return int(env_cfg["n_envs"])
    return min(max((os.cpu_count() or 1) - env_cfg["reserve_cpus"], 1), env_cfg["max_envs"])


def _apply_smoke(tcfg: dict) -> dict:
    """The same pipeline, every size shrunk (configs/training.yaml `smoke`): checks the plumbing in about a minute."""
    out, smoke = copy.deepcopy(tcfg), tcfg["smoke"]
    out["env"]["n_envs"] = smoke["n_envs"]
    out["ppo"].update(n_steps=smoke["n_steps"], batch_size=smoke["batch_size"])
    out["bc"].update(samples=smoke["bc_samples"], epochs=smoke["bc_epochs"])
    for stage in out["curriculum"]:
        stage["decisions"] = smoke["decisions_per_stage"]
    return out


def _plan_stages(tcfg: dict) -> list[dict]:
    """Decisions per curriculum stage from the wall-clock budget (D210): hours × 3600 × decisions_per_s × share.

    A stage that already has `decisions` (the smoke run) keeps it. Why decisions and not seconds: the learning-rate
    schedule and the stage boundaries stay fixed numbers, so a run is reproducible from its config and seed; the
    wall clock only enters through `budget.stop_at_hours` (a safety stop)."""
    budget, stages = tcfg["budget"], copy.deepcopy(tcfg["curriculum"])
    if all("decisions" in stage for stage in stages):
        return stages
    shares = [float(stage["share"]) for stage in stages]
    if any(s <= 0 for s in shares) or abs(sum(shares) - 1.0) > 1e-6:
        raise ValueError(f"curriculum shares must be positive and sum to 1, got {shares}")
    total = float(budget["hours"]) * 3600.0 * float(budget["decisions_per_s"])
    for stage, share in zip(stages, shares, strict=True):
        stage["decisions"] = int(round(total * share))
    return stages


class _Deadline(BaseCallback):
    """Stops `learn` at the first decision after the wall-clock deadline (budget.stop_at_hours, D210)."""

    def __init__(self, deadline: float):
        super().__init__()
        self._deadline = deadline  # time.monotonic() value
        self.hit = False

    def _on_step(self) -> bool:
        if time.monotonic() >= self._deadline:
            self.hit = True
            return False  # SB3 ends this learn() call; train() then saves and skips the remaining stages
        return True


def _start_learning_rate(tcfg: dict) -> float:
    """Smaller start when PPO refines a cloned policy, so its first updates do not wipe what BC learned."""
    ppo = tcfg["ppo"]
    return ppo["learning_rate_after_bc"] if tcfg["bc"]["enabled"] else ppo["learning_rate"]


# Hidden-layer activation of the actor and critic heads (configs/training.yaml network.activation_fn, D208).
_ACTIVATIONS = {"relu": torch.nn.ReLU, "tanh": torch.nn.Tanh}


def _build_model(venv: VecEnv, tcfg: dict, seed: int, run_dir: Path) -> MaskablePPO:
    """MaskablePPO with the SectorCNN features and the hyper-parameters of configs/training.yaml."""
    net, ppo = tcfg["network"], tcfg["ppo"]
    learning_rate = _start_learning_rate(tcfg)
    policy_kwargs = {
        "features_extractor_class": SectorCNN,
        "features_extractor_kwargs": {
            key: net[key] for key in ("conv_channels", "sector_channels", "grid_features", "vec_features")
        },
        "net_arch": {"pi": list(net["policy_layers"]), "vf": list(net["value_layers"])},
        "share_features_extractor": bool(net["share_features_extractor"]),
        "activation_fn": _ACTIVATIONS[net["activation_fn"]],
        "keep_bonus_init": float(net["keep_bonus_init"]),  # D209
    }
    return MaskablePPO(
        _KeepOrderPolicy,  # MultiInputPolicy + per-slot "keep the current sector" bonus (D209)
        venv,
        learning_rate=learning_rate,
        n_steps=ppo["n_steps"],
        batch_size=ppo["batch_size"],
        n_epochs=ppo["n_epochs"],
        gamma=GAMMA,
        gae_lambda=ppo["gae_lambda"],
        clip_range=ppo["clip_range"],
        ent_coef=ppo["ent_coef"],
        vf_coef=ppo["vf_coef"],
        max_grad_norm=ppo["max_grad_norm"],
        target_kl=ppo["target_kl"],
        policy_kwargs=policy_kwargs,
        tensorboard_log=str(run_dir / "tb"),
        device=tcfg["env"]["device"],
        seed=seed,
        verbose=1,
    )


class _MaskAudit(BaseCallback):
    """Counts actions the learner took that its mask forbade (acceptance row "masked actions taken": must be 0).

    Read from MaskablePPO's rollout loop before the env sees the action, so the env's own fallback cannot hide one."""

    def __init__(self):
        super().__init__()
        self.violations = 0
        self.checked = 0

    def _on_step(self) -> bool:
        actions, masks = self.locals["actions"], self.locals["action_masks"]
        offsets = np.concatenate([[0], np.cumsum(self.model.action_space.nvec)[:-1]])
        for action, mask in zip(actions, masks, strict=True):
            self.violations += int(not mask[offsets + action].all())
            self.checked += 1
        return True


def _reload_check(
    model: MaskablePPO, path: Path, env_overrides: dict, map_source: str, seed: int, n_decisions: int
) -> dict:
    """Acceptance row "checkpoint save → reload": same weights and same actions on `n_decisions` real decisions."""
    reloaded = MaskablePPO.load(path, device=model.device)
    same_weights = all(
        torch.equal(a, b)
        for a, b in zip(
            model.policy.state_dict().values(), reloaded.policy.state_dict().values(), strict=True
        )
    )
    env = _make_env(env_overrides, map_source)
    obs, _ = env.reset(seed=seed)
    same_actions, n_checked = True, 0
    for _ in range(n_decisions):
        mask = env.action_masks()
        a1, _ = model.predict(obs, action_masks=mask, deterministic=True)
        a2, _ = reloaded.predict(obs, action_masks=mask, deterministic=True)
        same_actions &= bool(np.array_equal(a1, a2))
        n_checked += 1
        obs, _, terminated, truncated, _ = env.step(a1)
        if terminated or truncated:
            break
    return {"same_weights": same_weights, "same_actions": same_actions, "decisions_compared": n_checked}


def _log_startup(run_dir: Path, cfg: dict, tcfg: dict, n_envs: int, seed: int) -> None:
    """What each component is set up to do, before anything runs (train.log, D213)."""
    import sb3_contrib
    import stable_baselines3

    budget, stages = tcfg["budget"], tcfg["curriculum"]
    _runlog._log("LOGBOOK", "run", f"run folder {run_dir.name}; commit "
                 f"{(run_dir / 'commit.txt').read_text(encoding='utf-8').strip()}; "
                 + "; ".join((run_dir / "sim.txt").read_text(encoding="utf-8").split("\n")).strip("; "),
                 run_dir=str(run_dir), seed=seed)  # fmt: skip
    _runlog._log("ALMANAC", "plan",
                 f"budget {budget['hours']} h x {budget['decisions_per_s']} decisions/s = "
                 f"{sum(s['decisions'] for s in stages):,} decisions; stages "
                 + ", ".join(f"{s['name']} {s['decisions']:,}" for s in stages)
                 + f"; stop at budget hours: {budget['stop_at_hours']}",
                 hours=budget["hours"], decisions_per_s=budget["decisions_per_s"],
                 stages={s["name"]: s["decisions"] for s in stages})  # fmt: skip
    for s in stages:
        _runlog._log("ALMANAC", "stage_overrides", f"  stage {s['name']} overrides {json.dumps(s['env_overrides'])}")
    _runlog._log("ALMANAC", "sim_switches",
                 f"simulator: window {cfg['scenario']['window']['cells']} cells, obs_mode {cfg['scenario'].get('obs_mode')}, "
                 f"drones enabled {cfg['units']['drone']['enabled']} (off = drone slots masked, drones stay at base), "
                 f"fleet sampler {cfg['scenario']['fleet_sampler']['enabled']} (stages may switch it on)",
                 drones_enabled=cfg["units"]["drone"]["enabled"])  # fmt: skip
    ppo, net, bc = tcfg["ppo"], tcfg["network"], tcfg["bc"]
    _runlog._log("ALMANAC", "learner_settings",
                 f"PPO n_steps {ppo['n_steps']} x {n_envs} envs, batch {ppo['batch_size']}, epochs {ppo['n_epochs']}, "
                 f"lr {ppo['learning_rate_after_bc'] if bc['enabled'] else ppo['learning_rate']} -> x{ppo['lr_final_fraction']}, "
                 f"clip {ppo['clip_range']}, target_kl {ppo['target_kl']}, entropy {ppo['ent_coef']}, reward scale "
                 f"{ppo['reward_scale']}; network {net['conv_channels']}/{net['sector_channels']} channels, "
                 f"{net['activation_fn']} heads, separate CNNs {not net['share_features_extractor']}, keep bonus start "
                 f"{net['keep_bonus_init']}; BC {bc['samples']} samples from {bc['teacher']} (enabled {bc['enabled']})",
                 ppo=ppo, network=net, bc=bc)  # fmt: skip
    ram = _runlog._ram_used()
    _runlog._log("AFTERBURNER", "machine",
                 f"{platform.platform()}, Python {platform.python_version()}, {os.cpu_count()} logical CPUs, "
                 f"{n_envs} simulator workers (1 BLAS thread each)"
                 + (f", RAM {ram[0]:.1f} / {ram[1]:.1f} GB used" if ram else ""),
                 cpus=os.cpu_count(), n_envs=n_envs)  # fmt: skip
    gpu = torch.cuda.get_device_name(0) if torch.cuda.is_available() else "none"
    _runlog._log("COMMANDER", "stack",
                 f"torch {torch.__version__} (CUDA {torch.version.cuda}, GPU {gpu}, device setting "
                 f"{tcfg['env']['device']}), stable-baselines3 {stable_baselines3.__version__}, sb3-contrib "
                 f"{sb3_contrib.__version__}, numpy {np.__version__}", gpu=gpu)  # fmt: skip


def _log_model(model: MaskablePPO) -> None:
    """Network sizes and the action space the commander works on (train.log, D213)."""
    policy = model.policy

    def count(module) -> int:
        return sum(p.numel() for p in module.parameters())

    nvec = model.action_space.nvec
    _runlog._log("COMMANDER", "model",
                 f"model on {model.device}: actor CNN {count(policy.pi_features_extractor):,} params, critic CNN "
                 f"{count(policy.vf_features_extractor):,}, heads {count(policy.mlp_extractor) + count(policy.action_net) + count(policy.value_net):,}, "
                 f"total {count(policy):,}", params=count(policy))  # fmt: skip
    _runlog._log("PACT", "spaces",
                 f"observation grid {tuple(model.observation_space['grid'].shape)}, vec {model.observation_space['vec'].shape[0]}; "
                 f"action {len(nvec)} dims (sector, mode per slot), {int(nvec.sum())} logits",
                 action_dims=len(nvec), logits=int(nvec.sum()))  # fmt: skip


def _stage_logger(run_dir: Path, stage: str, n_epochs: int) -> Logger:
    """SB3 logger for one stage: the console table, TensorBoard (tb/<stage>_0, as before) and train.log (D213)."""
    tb_dir = run_dir / "tb" / f"{stage}_0"
    return Logger(str(tb_dir), [HumanOutputFormat(sys.stdout), TensorBoardOutputFormat(str(tb_dir)),
                                _runlog._LogWriter(n_epochs)])  # fmt: skip


def train(seed: int, name: str = "commander", smoke: bool = False) -> Path:
    """Run the whole recipe and return the run folder (model at <run>/model.zip). See the module docstring."""
    started = time.monotonic()  # the budget counts the whole run, BC included
    tcfg = read_config_file("training")
    if smoke:
        tcfg = _apply_smoke(tcfg)
    tcfg["curriculum"] = _plan_stages(tcfg)  # each stage now has its `decisions` (saved with the run)
    cfg = load_config()
    for stage in tcfg["curriculum"]:
        _check_overrides(cfg, stage["env_overrides"])
    cfg["training"] = tcfg  # saved with the run (the sim config hash covers the simulator sections only)
    run_dir = new_run_dir(name + ("_smoke" if smoke else ""), cfg, seed)
    log_cfg, log_dir = tcfg["logging"], run_dir / "logs"
    _runlog._setup(log_dir, "train", log_cfg, "main", console=True)
    _runlog._set_stage("setup")
    single_threaded_workers()
    n_envs, map_source = _resolve_n_envs(tcfg["env"]), tcfg["env"]["map_source"]
    _log_startup(run_dir, cfg, tcfg, n_envs, seed)
    try:
        return _run(run_dir, cfg, tcfg, n_envs, map_source, seed, started, log_cfg, log_dir)
    except BaseException:
        _runlog._log("COMMANDER", "crash", "training stopped by an error (traceback below)", logging.CRITICAL,
                     exc_info=True)  # fmt: skip
        raise


def _run(
    run_dir: Path, cfg: dict, tcfg: dict, n_envs: int, map_source: str, seed: int, started: float,
    log_cfg: dict, log_dir: Path,
) -> Path:  # fmt: skip
    """BC, the PPO stages and the checks (the body of `train`, so `train` can log any crash with its traceback)."""
    every = max(tcfg["ppo"]["checkpoint_every"] // n_envs, 1)
    audit, episode_stats = _MaskAudit(), _EpisodeStats()
    budget = tcfg["budget"]
    deadline = _Deadline(started + float(budget["hours"]) * 3600.0 if budget["stop_at_hours"] else float("inf"))
    run_total = sum(stage["decisions"] for stage in tcfg["curriculum"])
    seed_stride = tcfg["checks"]["stage_seed_stride"]
    model: MaskablePPO | None = None
    stages, learn_seconds, learn_decisions = [], 0.0, 0
    for index, stage in enumerate(tcfg["curriculum"]):
        _runlog._set_stage(stage["name"])
        t_venv = time.perf_counter()
        venv = _make_venv(
            stage["env_overrides"],
            n_envs,
            map_source,
            seed + seed_stride * index,
            tcfg["ppo"]["reward_scale"],
            log_cfg,
            log_dir,
            stage["name"],
        )
        _runlog._log("ARENA", "workers_started",
                     f"stage {stage['name']} ({index + 1}/{len(tcfg['curriculum'])}): {n_envs} simulator workers started "
                     f"in {time.perf_counter() - t_venv:.1f} s, seed {seed + seed_stride * index}, "
                     f"{stage['decisions']:,} decisions planned", stage=stage["name"],
                     decisions=stage["decisions"])  # fmt: skip
        if model is None:
            model = _build_model(venv, tcfg, seed, run_dir)
            _log_model(model)
            if tcfg["bc"]["enabled"]:
                _runlog._set_stage("bc")
                _warm_start(model, venv, tcfg["bc"], seed, run_dir)
                _runlog._set_stage(stage["name"])
        else:
            model.set_env(venv)
        model.set_logger(_stage_logger(run_dir, stage["name"], tcfg["ppo"]["n_epochs"]))
        runlog = _runlog._RunLogCallback(stage["name"], run_total, started, deadline._deadline, run_dir / "checkpoints")
        checkpoints = CheckpointCallback(every, str(run_dir / "checkpoints"), name_prefix=stage["name"])
        start, before = time.perf_counter(), model.num_timesteps
        model.lr_schedule = _RunLinearSchedule(
            _start_learning_rate(tcfg),
            tcfg["ppo"]["lr_final_fraction"],
            before + stage["decisions"],
            run_total,
        )
        model.learn(
            stage["decisions"], callback=CallbackList([checkpoints, audit, episode_stats, runlog, deadline]),
            tb_log_name=stage["name"],
            reset_num_timesteps=False,
        )  # fmt: skip
        seconds, done = time.perf_counter() - start, model.num_timesteps - before
        learn_seconds, learn_decisions = learn_seconds + seconds, learn_decisions + done
        stages.append({"name": stage["name"], "decisions": done, "planned": stage["decisions"],
                       "seconds": round(seconds, 1), "decisions_per_s": round(done / seconds, 1),
                       "stopped_at_budget_hours": deadline.hit})  # fmt: skip
        (run_dir / "stages.json").write_text(json.dumps(stages, indent=1), encoding="utf-8")
        _runlog._log("COMMANDER", "stage_end",
                     f"stage {stage['name']} done: {done:,} of {stage['decisions']:,} decisions in {seconds / 3600:.2f} h "
                     f"({done / seconds:.0f} decisions/s); masked actions taken so far {audit.violations}",
                     **stages[-1])  # fmt: skip
        venv.close()
        if deadline.hit:
            _runlog._log("COMMANDER", "deadline",
                         f"wall-clock budget of {tcfg['budget']['hours']} h reached: remaining stages skipped",
                         logging.WARNING)  # fmt: skip
            break  # out of wall-clock budget: the remaining stages are skipped (listed as planned in config.yaml)
    _runlog._set_stage("end")
    model.save(run_dir / "model")
    _runlog._log("LOGBOOK", "model_saved", f"model saved: {run_dir.name}/model.zip")
    check = {
        "window_cells": cfg["scenario"]["window"]["cells"],
        "n_envs": n_envs,
        "device": str(model.device),
        "decisions_per_s_incl_learning": round(learn_decisions / learn_seconds, 1),
        "planned_decisions": run_total,
        "learned_decisions": learn_decisions,
        "run_hours": round((time.monotonic() - started) / 3600.0, 2),
        "stopped_at_budget_hours": deadline.hit,
        "masked_actions_taken": audit.violations,
        "actions_checked": audit.checked,
        **_reload_check(
            model,
            run_dir / "model.zip",
            tcfg["curriculum"][-1]["env_overrides"],
            map_source,
            seed,
            tcfg["checks"]["reload_decisions"],
        ),  # fmt: skip
    }
    (run_dir / "training_check.json").write_text(json.dumps(check, indent=1), encoding="utf-8")
    _runlog._log("COMMANDER", "checks",
                 f"training checks: {check['learned_decisions']:,} decisions learned in {check['run_hours']} h, "
                 f"{check['decisions_per_s_incl_learning']} decisions/s incl. learning, masked actions taken "
                 f"{check['masked_actions_taken']} of {check['actions_checked']:,}, reload same weights "
                 f"{check['same_weights']} / same actions {check['same_actions']}", **check)  # fmt: skip
    return run_dir


def _warm_start(model: MaskablePPO, venv: VecEnv, bc_cfg: dict, seed: int, run_dir: Path) -> None:
    """Behaviour cloning from `bc_cfg["teacher"]` on the first stage's envs; the losses go to <run>/bc.json."""
    start = time.perf_counter()
    _runlog._log("DOCTRINE", "teacher", f"behaviour cloning: teacher '{bc_cfg['teacher']}' plays "
                 f"{bc_cfg['samples']:,} decisions on the first stage's workers", teacher=bc_cfg["teacher"])  # fmt: skip
    demos = collect_demonstrations(venv, get_policy(bc_cfg["teacher"]), bc_cfg["samples"], seed)
    collect_s = time.perf_counter() - start
    # The returns came through the reward scale; bc.json reports them back in env units.
    scale = venv._scale if isinstance(venv, _ScaleReward) else 1.0
    # Early stopping (D208): the last `holdout_fraction` of the samples (the last finished episodes) are held out, and
    # BC keeps the weights of the epoch with the lowest held-out actor loss; `epochs` is then the maximum.
    fit_on, held = _split_holdout(demos, bc_cfg["holdout_fraction"])
    history = _fit(
        model,
        fit_on,
        held,
        bc_cfg["epochs"],
        bc_cfg["batch_size"],
        bc_cfg["learning_rate"],
        bc_cfg["value_coef"],
        seed,
    )
    report = {"teacher": bc_cfg["teacher"], "samples": len(demos["ret"]), "held_out_samples": len(held["ret"]),
              "teacher_invalid_dropped": demos["teacher_invalid"], "collect_seconds": round(collect_s, 1),
              "reward_scale": scale, "mean_teacher_return_to_go_env_units": float(demos["ret"].mean() / scale),
              "epochs": history}  # fmt: skip
    (run_dir / "bc.json").write_text(json.dumps(report, indent=1), encoding="utf-8")
    best = next((row for row in history if row.get("best")), history[-1])
    _runlog._log("COMMANDER", "bc_done",
                 f"behaviour cloning done in {(time.perf_counter() - start) / 60:.1f} min: kept epoch {best['epoch']} of "
                 f"{len(history)}, per-order agreement {best['agree_dim']:.3f}, actor loss {best['actor_loss']:.2f}, "
                 f"held-out {best.get('held_out_actor_loss', float('nan')):.2f}, value loss {best['value_loss']:.3f}",
                 **{k: v for k, v in report.items() if k != "epochs"}, best=best)  # fmt: skip
