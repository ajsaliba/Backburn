"""Reproducible experiment folders (CLAUDE.md hard rule 3, `/experiment-run` skill).

    run_dir = new_run_dir("ppo_heli_only", cfg, seed=0)
    → experiments/20261014-2315_ppo_heli_only/{config.yaml, seed.txt, commit.txt, sim.txt}

Every result must be traceable to: the exact configs, the seed, the git commit, and the simulator version
(sim_version + config hash). Heavy outputs (checkpoints/, tb/) are gitignored.
"""

from __future__ import annotations

import datetime as dt
import subprocess
from pathlib import Path

import yaml

from src.config import ROOT, config_hash

EXPERIMENTS_DIR = ROOT / "experiments"


def git_commit() -> str:
    """Current commit hash, with "+dirty" if there are uncommitted changes (commit before real runs!)."""
    try:
        head = subprocess.run(
            ["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True
        ).stdout.strip()
        # experiments/ itself is excluded: other runs' output folders are not code changes (with it, parallel
        # runs marked each other "+dirty").
        dirty = subprocess.run(
            ["git", "status", "--porcelain", "--", ".", ":(exclude)experiments"],
            cwd=ROOT, capture_output=True, text=True,
        ).stdout  # fmt: skip
        return head + ("+dirty" if dirty.strip() else "")
    except OSError:
        return "unknown"


def new_run_dir(name: str, cfg: dict, seed: int) -> Path:
    """Create experiments/<YYYYMMDD-HHMM>_<name>/ with config, seed, commit and simulator version."""
    stamp = dt.datetime.now().strftime("%Y%m%d-%H%M")
    run_dir = EXPERIMENTS_DIR / f"{stamp}_{name}"
    run_dir.mkdir(parents=True, exist_ok=False)
    (run_dir / "config.yaml").write_text(
        yaml.safe_dump(cfg, sort_keys=False, allow_unicode=True), encoding="utf-8"
    )
    (run_dir / "seed.txt").write_text(f"{seed}\n", encoding="utf-8")
    (run_dir / "commit.txt").write_text(git_commit() + "\n", encoding="utf-8")
    (run_dir / "sim.txt").write_text(
        f"sim_version: {cfg['sim']['sim_version']}\nconfig_hash: {config_hash(cfg)}\n", encoding="utf-8"
    )
    return run_dir
