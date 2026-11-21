"""Reproducible experiment folders (CLAUDE.md hard rule 3, `/experiment-run` skill).

    run_dir = new_run_dir("ppo_heli_only", cfg, seed=0)
    → experiments/20261014-2315_ppo_heli_only/{config.yaml, seed.txt, commit.txt, sim.txt}

Every result must be traceable to: the exact configs, the seed, the git commit, and the simulator version
(sim_version + config hash). Heavy outputs (checkpoints/, tb/) are gitignored.
"""

from __future__ import annotations

import datetime as dt
import json
import subprocess
from pathlib import Path

import yaml

from src.config import ROOT, config_hash

EXPERIMENTS_DIR = ROOT / "experiments"
_BUILD_INFO = ROOT / "BUILD_INFO.json"  # written by deploy/training/package.ps1 into a training package (D211)


def _package_commit() -> str:
    """Commit of a training package (a copy without .git): "<commit>[+dirty]+pkg<files hash>", or "unknown".

    The files hash (SHA-256 of the package's file manifest) identifies exactly which files were shipped, which
    matters when the package was built from uncommitted work."""
    try:
        info = json.loads(_BUILD_INFO.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return "unknown"
    return f"{info['commit']}{'+dirty' if info['dirty'] else ''}+pkg{info['files_sha256'][:12]}"


def git_commit() -> str:
    """Current commit hash, with "+dirty" if there are uncommitted changes (commit before real runs!).

    In a training package (no .git, or no git installed) the commit comes from BUILD_INFO.json instead (D211)."""
    try:
        top = subprocess.run(
            ["git", "rev-parse", "--show-toplevel"], cwd=ROOT, capture_output=True, text=True
        ).stdout.strip()
        if not top or Path(top).resolve() != ROOT.resolve():
            return _package_commit()  # not this repository (an unpacked package, maybe inside another repo)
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
    except OSError:  # git is not installed (a fresh training PC)
        return _package_commit()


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
