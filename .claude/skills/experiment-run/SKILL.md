---
name: experiment-run
description: Run training or evaluation experiments the reproducible way — config YAML + seed + git commit saved under experiments/<run_id>/, baselines always reported next to RL, held-out test set untouched, mean ± 95% CI over ≥5 seeds. Use for any PPO/Q-learning/DP training run, evaluation, ablation, sensitivity analysis or when reporting numbers.
---

# Experiments

Protocol (PROJECT.md §7, CLAUDE.md rules 2–5):
1. Commit first (`git status` clean) — the run records `git rev-parse HEAD`.
2. Run dir `experiments/<YYYYMMDD-HHMM>_<name>/` containing `config.yaml`, `seed.txt`, `commit.txt`,
   `metrics.csv`, TensorBoard logs in `tb/`, checkpoints in `checkpoints/` (gitignored).
   `src/experiments.py::new_run_dir()` creates it.
3. Training: no training code exists yet (D168). The training component lands in `src/agents/` with its own entry
   script and config (arrival checklist: `docs/system/EXTENDING.md` §4); on Windows, worker processes need the
   `if __name__ == "__main__":` guard and `single_threaded_workers()` first.
4. Evaluation always runs the same scenarios for: do-nothing, random, nearest-flames (+ baselines 4–6
   when they exist) **and** the agent. Report hectares burned, value lost, time to fire-out, water used,
   flight minutes, crew safety violations as mean ± 95% CI over ≥5 seeds.
5. Results tables/plots always show baselines next to RL. If RL loses, say so plainly.
6. Never evaluate on training tiles and call it generalization; never train on `split: test` tiles.

Install the RL stack once: `uv sync --extra rl` (PyTorch with CUDA on the RTX 4050:
see README "GPU" section).
