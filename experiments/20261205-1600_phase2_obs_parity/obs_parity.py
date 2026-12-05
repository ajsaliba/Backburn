"""Phase 2 check 3: is the observation the model trained on identical to the one it is evaluated on?

Same fire (a val-v2 entry on a TRAIN tile, so the training env can open it), same seed, same actions, in lockstep:
- training stack: `src.agents.train._make_venv(stage overrides, 2 workers)` = SubprocVecEnv -> VecMonitor -> reward
  scale, exactly the wrappers of the 72 h run (worker 0 is reset onto the entry with env_method; worker 1 plays on);
- evaluation env: `WildfireEnv(split, map_source="tiles")` + `reset(seed=sim_seed, options={"spec": spec})`, as
  validate_training.py / run_set do.
Per decision: grid and vec bit for bit (and dtype), the mask, the minute, reward (training reward / scale), and what
the PPO model does with each observation (action + value). Stages: calm (BC + first PPO stage) and full.
Run from the sim-v3 worktree with the repo's .venv; local diagnostic (uses private training names).
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path.cwd()
sys.path.insert(0, str(ROOT))
RUN = Path(r"g:/LAU/7th semester/Reinforcement learning/Porject/Codebase/experiments/20261125-1532_commander")


def _compare(stage: dict, spec: dict, model, scale: float, max_decisions: int) -> dict:
    import numpy as np
    import torch
    from sb3_contrib.common.maskable.utils import get_action_masks

    from src.agents import train as T
    from src.env.wildfire_env import WildfireEnv
    from src.policies import get_policy

    nearest, idle = get_policy("nearest"), get_policy("do_nothing")
    rng = np.random.default_rng(0)
    venv = T._make_venv(stage["env_overrides"], 2, "tiles", 1, scale)
    obs_v = venv.reset()
    (obs0, _info0), = venv.env_method("reset", seed=spec["sim_seed"], options={"spec": spec}, indices=[0])
    env = WildfireEnv(split="train", map_source="tiles")
    obs_e, _ = env.reset(seed=spec["sim_seed"], options={"spec": spec})
    fleet_v = venv.get_attr("fleet", indices=[0])[0]
    out = {"stage": stage["name"], "scenario": spec["id"], "tile": spec["tile"],
           "fleet_same": [int(t) for t in fleet_v] == [int(t) for t in env.fleet],
           "reset_obs_same": all(np.array_equal(obs0[k], obs_e[k]) for k in obs_e),
           "dtypes": {k: [str(obs_e[k].dtype), str(env.observation_space[k].dtype)] for k in obs_e}}  # fmt: skip
    cur_v = {k: v[0] for k, v in obs_v.items()}
    cur_v = {k: np.asarray(obs0[k]) for k in obs0}  # worker 0 now plays the entry
    other = {k: v[1] for k, v in obs_v.items()}
    stats = {"decisions": 0, "grid_diff_max": 0.0, "vec_diff_max": 0.0, "grid_same": 0, "vec_same": 0,
             "mask_same": 0, "minute_same": 0, "reward_rel_err_max": 0.0, "action_same": 0, "value_diff_max": 0.0,
             "vec_dtype_through_vecenv": None}  # fmt: skip
    for _ in range(max_decisions):
        mask_v = get_action_masks(venv)
        mask_e = env.action_masks()
        stats["mask_same"] += int(np.array_equal(mask_v[0], mask_e))
        a_v, _ = model.predict(cur_v, action_masks=mask_v[0], deterministic=True)
        a_e, _ = model.predict(obs_e, action_masks=mask_e, deterministic=True)
        stats["action_same"] += int(np.array_equal(a_v, a_e))
        with torch.no_grad():
            v_v = model.policy.predict_values(model.policy.obs_to_tensor(cur_v)[0]).item()
            v_e = model.policy.predict_values(model.policy.obs_to_tensor(obs_e)[0]).item()
        stats["value_diff_max"] = max(stats["value_diff_max"], abs(v_v - v_e))
        act = nearest(obs_e, mask_e, env.fleet, rng)  # the same order for both copies of the fire
        act_other = idle(other, mask_v[1], venv.get_attr("fleet", indices=[1])[0], rng)
        obs_v, r_v, d_v, _ = venv.step(np.stack([act, act_other]))
        obs_e, r_e, te, tr, _ = env.step(act)
        stats["decisions"] += 1
        if d_v[0] or te or tr:
            stats["ended_together"] = bool(d_v[0]) == bool(te or tr)
            break
        cur_v = {k: v[0] for k, v in obs_v.items()}
        other = {k: v[1] for k, v in obs_v.items()}
        stats["vec_dtype_through_vecenv"] = str(cur_v["vec"].dtype)
        g = float(np.abs(cur_v["grid"].astype(np.float64) - obs_e["grid"]).max())
        v = float(np.abs(cur_v["vec"].astype(np.float64) - obs_e["vec"]).max())
        stats["grid_diff_max"], stats["vec_diff_max"] = max(stats["grid_diff_max"], g), max(stats["vec_diff_max"], v)
        stats["grid_same"] += int(np.array_equal(cur_v["grid"], obs_e["grid"]))
        stats["vec_same"] += int(np.array_equal(cur_v["vec"], obs_e["vec"]))
        stats["minute_same"] += int(venv.get_attr("t", indices=[0])[0] == env.t)
        if abs(r_e) > 1e-12:
            stats["reward_rel_err_max"] = max(stats["reward_rel_err_max"], abs(r_v[0] / scale - r_e) / abs(r_e))
    venv.close()
    out.update(stats)
    return out


def main() -> None:
    import yaml
    from sb3_contrib import MaskablePPO

    from src.config import load_config
    from src.eval.run_set import load_set
    from src.mapprep.catalog import MAPS_DIR, tile_split
    from src.mapprep.tilemap import TileMap

    tcfg = yaml.safe_load((RUN / "config.yaml").read_text(encoding="utf-8"))["training"]
    scale = json.loads((RUN / "reward_scale.json").read_text())["reward_scale"]
    model = MaskablePPO.load(RUN / "checkpoints" / "full_3366240_steps.zip", device="cpu")
    cfg = load_config()
    train_specs = [s for s in load_set("val_v2") if tile_split(TileMap.load(MAPS_DIR / s["tile"]), cfg) == "train"]
    print(f"val_v2 entries on train tiles: {len(train_specs)}")
    picks = [train_specs[0], train_specs[len(train_specs) // 2], train_specs[-1]]
    results = []
    for stage in (tcfg["curriculum"][0], tcfg["curriculum"][2]):
        for spec in picks:
            r = _compare(stage, spec, model, scale, max_decisions=72)
            print(json.dumps(r))
            results.append(r)
    Path(sys.argv[1]).write_text(json.dumps(results, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
