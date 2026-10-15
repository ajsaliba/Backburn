"""PPO THROUGHPUT check (FIX_BRIEF Phase 6): does the W3 training plan fit this laptop? Not a training run.

Runs MaskablePPO (sb3-contrib) with the default MultiInputPolicy on N SubprocVecEnv workers on the GPU for a fixed
wall-clock budget, and reports decisions/s INCLUDING learning, plus peak GPU memory. Nothing learned is saved or
reported (scope rule 2026-10-15: no learning results this round). Worker start-up (map loading) is not timed.

Caveat: the default MultiInputPolicy flattens the 14×128×128 grid into an MLP (the grid is float32 with 14 channels,
so SB3 does not treat it as an image). The real agent will need a CNN feature extractor (later brief), which changes
the GPU cost. Run: uv run python scripts/ppo_throughput_check.py [--workers 10] [--seconds 150]
"""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.parallel import single_threaded_workers  # noqa: E402


def make_env(rank: int):
    """Factory for one training-split env (separate seed per worker)."""

    def _init():
        from src.env.wildfire_env import WildfireEnv

        env = WildfireEnv(map_source="auto")
        env.reset(seed=1000 + rank)
        return env

    return _init


def main() -> None:
    import torch
    from sb3_contrib import MaskablePPO
    from stable_baselines3.common.callbacks import BaseCallback
    from stable_baselines3.common.vec_env import SubprocVecEnv

    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--workers", type=int, default=10)
    parser.add_argument("--seconds", type=float, default=150.0, help="wall-clock budget for learn()")
    args = parser.parse_args()

    class StopAfter(BaseCallback):
        """Stop learn() after the time budget; remember when the first step happened."""

        def __init__(self, seconds: float):
            super().__init__()
            self.seconds, self.start = seconds, None

        def _on_step(self) -> bool:
            if self.start is None:
                self.start = time.perf_counter()
            return time.perf_counter() - self.start < self.seconds

    single_threaded_workers()  # 1 BLAS thread per worker, or 10 workers exhaust RAM on Windows
    device = "cuda" if torch.cuda.is_available() else "cpu"
    venv = SubprocVecEnv([make_env(i) for i in range(args.workers)])
    model = MaskablePPO(
        "MultiInputPolicy", venv, n_steps=128, batch_size=256, n_epochs=4, device=device, verbose=0
    )
    params = sum(p.numel() for p in model.policy.parameters())
    if device == "cuda":
        torch.cuda.reset_peak_memory_stats()
    stop = StopAfter(args.seconds)
    model.learn(total_timesteps=10**9, callback=stop)
    seconds = time.perf_counter() - stop.start
    decisions = model.num_timesteps
    print(
        f"device {device} ({torch.cuda.get_device_name(0) if device == 'cuda' else 'cpu'}) · workers {args.workers}"
    )
    print(f"policy parameters {params:,} (default MultiInputPolicy, grid flattened into an MLP)")
    print(
        f"decisions {decisions:,} in {seconds:.0f} s = {decisions / seconds:.1f} decisions/s INCLUDING learning"
    )
    if device == "cuda":
        print(f"peak GPU memory allocated {torch.cuda.max_memory_allocated() / 2**20:,.0f} MiB")
    venv.close()


if __name__ == "__main__":  # needed on Windows: SubprocVecEnv workers re-import this file
    main()
