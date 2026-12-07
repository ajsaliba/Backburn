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

Brain trace for the viewer's Brain mode (D241): play one scenario with a trained model and record, per decision,
what the network saw, every layer's activations, each unit's probabilities, saliency and the critic's judgement
(record the same scenario as an episode first, with the same tile / seed / hour):
    uv run python scripts/make_sample_episode.py --policy ppo:experiments/<run>/model --tile chouf_01 --seed 13 --start-hour 9
    uv run python scripts/train_commander.py --explain experiments/<run>/model --tile chouf_01 --seed 13 --hour 9
A frozen validation fire, next to its recorded episode `<scenario>_<label>` (scripts/record_validation_replays.py):
    uv run python scripts/train_commander.py --explain experiments/<run>/model.zip --spec val_bentael_01_00_v2 --hour 9 --label U1b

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
    parser.add_argument(
        "--explain", metavar="MODEL", help="write a brain trace of MODEL for the viewer (D241)"
    )
    parser.add_argument("--tile", help="--explain: the tile of the scenario (train or validation tile)")
    parser.add_argument("--hour", type=float, help="--explain: local start hour, e.g. 9 (default: sampled)")
    parser.add_argument(
        "--label", default="ppo", help="--explain: the model's name in the run id, e.g. U1b (default: ppo)"
    )
    parser.add_argument(
        "--spec",
        help="--explain: a frozen val-v2 scenario id instead of --tile/--seed (the fire of record_validation_replays.py)",
    )
    parser.add_argument(
        "--run-id", help="--explain: name the trace after an existing episode (e.g. val_chouf_01_09_v2_U1b_demo1207)"
    )
    args = parser.parse_args()
    if args.explain:
        from src.agents._explain import _explain

        spec = None
        if args.spec:
            from src.eval.run_set import load_set

            specs = {s["id"]: s for s in load_set("val_v2")}  # validation only: test sets never reach the viewer
            if args.spec not in specs:
                parser.error(f"--spec {args.spec!r} is not a val-v2 scenario")
            spec = specs[args.spec]
        elif not args.tile:
            parser.error("--explain needs --tile (or --spec)")
        _explain(args.explain, args.tile, args.seed, args.hour, label=args.label, spec=spec, run_id=args.run_id)
        return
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
