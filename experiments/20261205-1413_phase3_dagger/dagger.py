"""Phase 3.2b: a better clone of the teacher, DAgger-lite (Ross et al. 2011, "dataset aggregation").

Phase 2 found the run's clone follows only 7.6 % of nearest's sector moves (238 episodes, calm only). Here:
  A. the teacher plays `--teacher-episodes` episodes, half on the calm stage, half on windy (the run's own stage
     settings, train tiles only); every decision is kept with probability `--keep-prob` (memory: 16 GB);
  fit 0: BC on A (keep bonus 4), early stopping on held-out episodes (D208);
  rounds 1..R: the CURRENT clone plays `--round-episodes` episodes (half calm, half windy), the teacher labels every
     state it visits (what the teacher would have ordered there), the samples are added to the data set; refit from
     the same initial weights with the next keep bonus of `--keep-schedule` (4 / 2 / 1);
  end: the full data set is also fitted with the other keep bonuses, so "4 / 2 / 1 per round" and "4 vs 2 vs 1 on the
     same data" are both answered.
Held-out = the last 10 % of the teacher episodes of each stage in A (never trained on). Per fit: whole-action
agreement, sector agreement (present units), sector-move recall (teacher moves a unit: does the clone follow?).
Labels the mask forbids (nearest names a sector for an empty slot of the episode's fleet) are replaced by the first
allowed choice and counted. Same network settings, seed, reward scale (0.4575) as the 72 h run.

    .venv/Scripts/python dagger.py --out experiments/<stamp>_phase3_dagger --teacher nearest
Large arrays live in <out>/checkpoints/ (gitignored, like the run's checkpoints).
"""

from __future__ import annotations

import argparse
import copy
import importlib.util
import json
import shutil
import sys
import time
from pathlib import Path

ROOT = Path.cwd()
sys.path.insert(0, str(ROOT))
HERE = Path(__file__).parent
RUN = ROOT / "experiments" / "20261125-1532_commander"
PHASE2 = ROOT / "experiments" / "20261205-1600_phase2_bc_only" / "rebuild_bc.py"
N_ENVS, SEED, CAPACITY = 10, 1, 60000

import numpy as np  # noqa: E402


def _phase2_helpers():
    spec = importlib.util.spec_from_file_location("rebuild_bc", PHASE2)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class Store:
    """Samples on disk (np.memmap): grid uint8, vec, mask, action (teacher label), ret (scaled), source tag."""

    def __init__(self, folder: Path, grid_shape, vec_size: int, mask_size: int, n_dims: int):
        from numpy.lib.format import open_memmap

        folder.mkdir(parents=True, exist_ok=True)
        shapes = {"grid": ((CAPACITY, *grid_shape), np.uint8), "vec": ((CAPACITY, vec_size), np.float32),
                  "mask": ((CAPACITY, mask_size), np.bool_), "action": ((CAPACITY, n_dims), np.int64),
                  "ret": ((CAPACITY,), np.float32), "source": ((CAPACITY,), np.int16)}  # fmt: skip
        self.arr = {k: open_memmap(folder / f"{k}.npy", mode="w+", dtype=d, shape=s) for k, (s, d) in shapes.items()}
        self.n = 0
        self.held: list[int] = []  # rows held out

    def add(self, rows: list[tuple], source: int, held: bool) -> None:
        for grid, vec, mask, action, ret in rows:
            if self.n >= CAPACITY:
                raise RuntimeError("store full: raise CAPACITY")
            for k, v in zip(("grid", "vec", "mask", "action", "ret", "source"),
                            (grid, vec, mask, action, ret, source), strict=True):  # fmt: skip
                self.arr[k][self.n] = v
            if held:
                self.held.append(self.n)
            self.n += 1

    def split(self) -> tuple[dict, dict]:
        """(train, held-out) as in-RAM arrays."""
        held = np.array(sorted(self.held), dtype=np.int64)
        train = np.setdiff1d(np.arange(self.n), held)
        pick = lambda rows: {k: np.asarray(v[rows]) for k, v in self.arr.items()}  # noqa: E731
        return pick(train), pick(held)


def _fix_labels(actions: np.ndarray, masks: np.ndarray, nvec: np.ndarray) -> tuple[np.ndarray, int]:
    """Replace label parts the mask forbids by the first allowed choice; returns (labels, parts fixed)."""
    offsets = np.concatenate([[0], np.cumsum(nvec)[:-1]])
    out, fixed = actions.copy(), 0
    for i in range(len(actions)):
        for d, (off, n) in enumerate(zip(offsets, nvec, strict=True)):
            if not masks[i][off + out[i, d]]:
                out[i, d] = int(np.flatnonzero(masks[i][off : off + n])[0])
                fixed += 1
    return out, fixed


def collect(venv, teacher, learner, n_episodes: int, keep_prob: float, rng, scale: float, gamma: float):
    """Play `n_episodes` finished episodes on `venv`; the learner acts (teacher when None), the teacher labels.

    Returns (list of finished episodes, each a list of kept (grid u8, vec, mask, label, scaled ret)), stats)."""
    from sb3_contrib.common.maskable.utils import get_action_masks

    nvec = np.asarray(venv.action_space.nvec)
    trng = [np.random.default_rng([SEED, 7, i]) for i in range(venv.num_envs)]
    obs = venv.reset()
    fleets = venv.get_attr("fleet")
    open_eps = [[] for _ in range(venv.num_envs)]
    done_eps, stats = [], {"decisions": 0, "label_parts_fixed": 0, "learner_equals_teacher": 0}
    while len(done_eps) < n_episodes:
        masks = get_action_masks(venv)
        labels = np.stack([teacher({k: v[i] for k, v in obs.items()}, masks[i], fleets[i], trng[i])
                           for i in range(venv.num_envs)]).astype(np.int64)  # fmt: skip
        labels, fixed = _fix_labels(labels, masks, nvec)
        stats["label_parts_fixed"] += fixed
        if learner is None:
            acts = labels
        else:
            acts, _ = learner.predict(obs, action_masks=masks, deterministic=True)
            stats["learner_equals_teacher"] += int((acts == labels).all(axis=1).sum())
        next_obs, rewards, dones, _ = venv.step(acts)
        stats["decisions"] += venv.num_envs
        for i in range(venv.num_envs):
            grid = np.rint(obs["grid"][i] * 255.0).astype(np.uint8)
            open_eps[i].append((grid, obs["vec"][i].copy(), masks[i].copy(), labels[i], float(rewards[i])))
            if dones[i]:
                running, rets = 0.0, []
                for step in reversed(open_eps[i]):
                    running = step[4] + gamma * running
                    rets.append(running)
                rets = rets[::-1]
                kept = [(g, v, m, a, np.float32(r * scale)) for (g, v, m, a, _), r in zip(open_eps[i], rets, strict=True)
                        if rng.random() < keep_prob]  # fmt: skip
                if len(done_eps) < n_episodes:
                    done_eps.append(kept)
                open_eps[i] = []
        if dones.any():
            fleets = venv.get_attr("fleet")
        obs = next_obs
    return done_eps, stats


def fit(venv, tcfg: dict, keep: float, train: dict, held: dict, out: Path, epochs: int, ph2) -> tuple:
    """BC from the run's initial weights with keep bonus `keep`; returns (model, metrics)."""
    import torch

    from src.agents import train as T
    from src.agents.bc import _fit, _obs
    from src.config import load_config
    from src.contract import FLEET_LAYOUT, UNIT_TYPE_NAMES, VEC_GLOBAL_FIELDS, VEC_UNIT_FIELDS

    out.mkdir(parents=True, exist_ok=True)
    vcfg = copy.deepcopy(tcfg)
    vcfg["network"]["keep_bonus_init"] = keep
    model = T._build_model(venv, vcfg, SEED, out)
    T._write_model_meta(out, load_config(), venv)
    b = vcfg["bc"]
    t0 = time.perf_counter()
    history = _fit(model, train, held, epochs, b["batch_size"], b["learning_rate"], b["value_coef"], SEED)
    model.save(out / "bc")
    policy, device = model.policy, model.device
    policy.set_training_mode(False)
    with torch.no_grad():
        pred = np.concatenate([
            policy.get_distribution(_obs(held, slice(s, s + 256), device), action_masks=held["mask"][s : s + 256])
            .get_actions(deterministic=True).cpu().numpy() for s in range(0, len(held["ret"]), 256)
        ])  # fmt: skip
    layout = [UNIT_TYPE_NAMES[int(t)] for t in FLEET_LAYOUT]
    rows = ph2._slot_rows(policy, held, device, layout, np.asarray(model.action_space.nvec), VEC_GLOBAL_FIELDS,
                          VEC_UNIT_FIELDS)  # fmt: skip
    summ = ph2._summary(rows, held["action"], pred)
    moves = [r for r in rows if r["teacher_sector"] != r["current_sector"]]
    best = next(r for r in history if r.get("best"))
    metrics = {
        "keep_bonus_init": keep, "train_samples": len(train["ret"]), "held_out_samples": len(held["ret"]),
        "best_epoch": best["epoch"], "epochs_max": epochs, "held_out_actor_loss": round(best["held_out_actor_loss"], 3),
        "held_whole_action_agree": round(summ["whole_action_agree_held_out"], 4),
        "held_sector_agree_present": round(summ["all"]["sector_agree"], 4),
        "held_sector_move_recall": round(float(np.mean([r["bc_sector"] == r["teacher_sector"] for r in moves])), 4),
        "held_teacher_moves": len(moves),
        "per_type_sector_agree": {t: round(summ[t]["sector_agree"], 4) for t in ("heli", "engine", "handcrew", "drone")},
        "keep_weight_after": [round(float(w), 2) for w in policy._keep_weight.detach().cpu()],
        "fit_minutes": round((time.perf_counter() - t0) / 60, 1),
    }  # fmt: skip
    (out / "bc_history.json").write_text(json.dumps(history, indent=1), encoding="utf-8")
    (out / "metrics.json").write_text(json.dumps(metrics, indent=1), encoding="utf-8")
    print(out.name, json.dumps(metrics), flush=True)
    return model, metrics


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--teacher", default="nearest")
    ap.add_argument("--teacher-episodes", type=int, default=1000)
    ap.add_argument("--round-episodes", type=int, default=300)
    ap.add_argument("--rounds", type=int, default=3)
    ap.add_argument("--keep-schedule", type=float, nargs="+", default=[4.0, 2.0, 1.0])
    ap.add_argument("--keep-prob", type=float, default=0.5)
    ap.add_argument("--epochs", type=int, default=20)
    ap.add_argument("--smoke", action="store_true")
    args = ap.parse_args()
    import yaml

    from src.agents import _runlog
    from src.agents import train as T
    from src.contract import GAMMA
    from src.parallel import single_threaded_workers
    from src.policies import get_policy

    tcfg = yaml.safe_load((RUN / "config.yaml").read_text(encoding="utf-8"))["training"]
    scale = json.loads((RUN / "reward_scale.json").read_text())["reward_scale"]
    stages = {s["name"]: s for s in tcfg["curriculum"]}
    args.out.mkdir(parents=True, exist_ok=False)
    shutil.copy(Path(__file__), args.out / "dagger.py")
    (args.out / "args.json").write_text(json.dumps({k: str(v) for k, v in vars(args).items()}, indent=1))
    _runlog._setup(args.out / "logs", "train", tcfg["logging"], "main", console=False)
    single_threaded_workers()
    ph2 = _phase2_helpers()
    teacher = get_policy(args.teacher)
    rng = np.random.default_rng([SEED, 3])
    report = {"teacher": args.teacher, "collect": [], "fits": []}
    store = None
    t_all = time.perf_counter()

    def play(stage: str, n: int, learner, source: int, held_tail: float) -> None:
        nonlocal store
        t0 = time.perf_counter()
        venv = T._make_venv(stages[stage]["env_overrides"], N_ENVS, tcfg["env"]["map_source"],
                            SEED + 1000 * source + (0 if stage == "calm" else 1), 1.0)  # fmt: skip
        if store is None:
            store = Store(args.out / "checkpoints" / "demos", venv.observation_space["grid"].shape,
                          venv.observation_space["vec"].shape[0], int(sum(venv.action_space.nvec)),
                          len(venv.action_space.nvec))  # fmt: skip
        eps, stats = collect(venv, teacher, learner, n, args.keep_prob, rng, scale, GAMMA)
        venv.close()
        n_held = int(round(held_tail * len(eps)))
        for k, ep in enumerate(eps):
            store.add(ep, source, held=k >= len(eps) - n_held)
        row = {"stage": stage, "source": source, "episodes": len(eps), "kept_samples": sum(map(len, eps)),
               "held_out_episodes": n_held, "minutes": round((time.perf_counter() - t0) / 60, 1), **stats}  # fmt: skip
        if learner is not None:
            row["learner_whole_action_equals_teacher"] = round(stats["learner_equals_teacher"] / stats["decisions"], 4)
        report["collect"].append(row)
        print("collect", json.dumps(row), flush=True)
        (args.out / "dagger.json").write_text(json.dumps(report, indent=1), encoding="utf-8")

    half = args.teacher_episodes // 2
    for stage in ("calm", "windy"):
        play(stage, half, None, 0, 0.1)
    keeps = args.keep_schedule
    model = None
    for r in range(args.rounds + 1):
        if r > 0:
            for stage in ("calm", "windy"):
                play(stage, args.round_episodes // 2, model, r, 0.0)
        train, held = store.split()
        venv = T._make_venv(stages["calm"]["env_overrides"], 1, tcfg["env"]["map_source"], SEED, 1.0)
        model, m = fit(venv, tcfg, keeps[min(r, len(keeps) - 1)], train, held, args.out / f"fit{r}", args.epochs, ph2)
        report["fits"].append({"name": f"fit{r}", "round": r, **m})
        del train, held
        if r == args.rounds:  # the same final data with the other keep bonuses
            for k in sorted(set(keeps) - {keeps[min(r, len(keeps) - 1)]}, reverse=True):
                train, held = store.split()
                _, m = fit(venv, tcfg, k, train, held, args.out / f"fit{r}_keep{k:g}", args.epochs, ph2)
                report["fits"].append({"name": f"fit{r}_keep{k:g}", "round": r, **m})
                del train, held
        venv.close()
        (args.out / "dagger.json").write_text(json.dumps(report, indent=1), encoding="utf-8")
    report["total_minutes"] = round((time.perf_counter() - t_all) / 60, 1)
    (args.out / "dagger.json").write_text(json.dumps(report, indent=1), encoding="utf-8")
    print("done", report["total_minutes"], "min")


if __name__ == "__main__":
    main()
