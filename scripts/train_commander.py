"""Train the commander (COMMANDER, D207): behaviour cloning from a rule, then MaskablePPO through the curriculum.

    uv sync --extra rl --extra gis --extra speed          # once: PyTorch (CUDA), Stable-Baselines3, sb3-contrib
    uv run python scripts/train_commander.py --smoke      # ~1-2 min end-to-end plumbing check (tiny sizes)
    uv run python scripts/train_commander.py --seed 0     # the real run (settings: configs/training.yaml)
    uv run tensorboard --logdir experiments               # watch it learn (rollout/ep_rew_mean, ep_value_lost ...)

Then judge it on the VALIDATION set with the baselines next to it (hard rule 2; the test set waits for --final):
    uv run python -m src.eval.run_set --set val --policies nearest line_ahead ppo:experiments/<run>/model

Abstract MDP (D224): counted model + value iteration + tabular Q-learning over rule strategies, then a results table
next to the baselines on val-v2 (settings: configs/training.yaml `mdp`):
    uv run python scripts/train_commander.py --mdp --seed 0

Learnability check (D223): BC + PPO on stage 1 only for 30 min, val-v2 evaluations every 20k decisions:
    uv run python scripts/train_commander.py --learnability --seed 0

Fine-tune with crash safety (D230, D235): continue a saved model with constant settings, anchored by a KL penalty,
checkpointed every 30 min and restarted from the last checkpoint after a crash (settings: configs/training.yaml
`finetune`; variants R1 R2 R3):
    uv run python scripts/train_commander.py --finetune R1 --supervise
    uv run python scripts/train_commander.py --finetune R1 --start <model.zip> --anchor <model.zip|start> --supervise
After a reboot or a killed window, continue the same run folder from its last checkpoint (supervised):
    uv run python scripts/train_commander.py --finetune-resume experiments/<run>

Commit before a real run: the run folder records the git commit (hard rule 3).
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.agents.train import train  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument(
        "--seed", type=int, default=0, help="seed of the model, the envs and the demonstrations"
    )
    parser.add_argument("--name", default="commander", help="run folder name after the time stamp")
    parser.add_argument("--smoke", action="store_true", help="tiny sizes: check the pipeline end to end")
    parser.add_argument(
        "--mdp", action="store_true", help="abstract MDP: value iteration + Q-learning (D224)"
    )
    parser.add_argument(
        "--learnability", action="store_true", help="30-min check: stage 1 only, val-v2 evaluations (D223)"
    )
    parser.add_argument(
        "--finetune", metavar="VARIANT", help="fine-tune a saved model (configs/training.yaml finetune)"
    )
    parser.add_argument("--start", help="--finetune: start model .zip (default: finetune.start)")
    parser.add_argument(
        "--anchor", help="--finetune: KL anchor, 'start' or a model .zip (default: finetune.anchor)"
    )
    parser.add_argument(
        "--supervise", action="store_true", help="--finetune: restart from the last checkpoint on a crash"
    )
    parser.add_argument(
        "--finetune-smoke", action="store_true", help="--finetune with tiny sizes (crash test)"
    )
    parser.add_argument(
        "--finetune-resume", metavar="RUN_DIR", help="continue a fine-tune run folder from its last checkpoint"
    )
    parser.add_argument(
        "--finetune-child", metavar="RUN_DIR", help=argparse.SUPPRESS
    )  # the supervised process
    args = parser.parse_args()
    if args.finetune_child:
        from src.agents._finetune import _child

        _child(Path(args.finetune_child))
        return
    if args.finetune_resume:
        from src.agents._finetune import _supervise

        sys.exit(_supervise(Path(args.finetune_resume).resolve()))
    if args.finetune:
        from src.agents._finetune import _child, _prepare, _supervise

        run_dir = _prepare(args.finetune, args.finetune_smoke, args.start, args.anchor)
        print(f"run folder: {run_dir}", flush=True)
        if args.supervise:
            sys.exit(_supervise(run_dir))
        _child(run_dir)
        return
    if args.mdp:
        from src.agents._mdp import _run_mdp

        print(f"\nrun folder: {_run_mdp(seed=args.seed)}")
        return
    if args.learnability:
        from src.agents.train import _apply_learnability, _train
        from src.config import read_config_file

        tcfg = _apply_learnability(read_config_file("training"))
        run_dir = _train(args.seed, args.name, tcfg, "_learnability")
    else:
        run_dir = train(seed=args.seed, name=args.name, smoke=args.smoke)
    model = (run_dir / "model").relative_to(ROOT).as_posix()
    print(f"\nrun folder: {run_dir}")
    print(
        f"evaluate:   uv run python -m src.eval.run_set --set val --policies nearest line_ahead ppo:{model}"
    )


if __name__ == "__main__":  # required on Windows: worker processes re-import this file
    main()
