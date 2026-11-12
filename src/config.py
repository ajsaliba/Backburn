"""Load the YAML configs into one plain dictionary.

Why plain dicts: they print nicely, serialise straight into the episode header and the
experiment folder, and need no extra class to explain. Access is `cfg["units"]["crew"]["tank_L"]`.
"""

from __future__ import annotations

import copy
import hashlib
import json
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parents[1]
CONFIG_DIR = ROOT / "configs"
SECTIONS = ["fire", "units", "scenario", "reward", "tiles", "tile_bank", "sim"]
# Sections that define the simulator; their hash identifies a sim version (configs/sim.yaml).
SIM_SECTIONS = ["fire", "units", "scenario", "reward", "tiles"]


def deep_merge(base: dict, override: dict) -> dict:
    """Return a copy of `base` with `override` merged in (nested dicts merge, the rest replaces)."""
    merged = copy.deepcopy(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(merged.get(key), dict):
            merged[key] = deep_merge(merged[key], value)
        else:
            merged[key] = copy.deepcopy(value)
    return merged


def load_config(overrides: dict[str, Any] | None = None, config_dir: Path = CONFIG_DIR) -> dict[str, Any]:
    """Read configs/{fire,units,scenario,reward,tiles}.yaml into {"fire": {...}, "units": {...}, ...}.

    `overrides` is merged on top, e.g. {"scenario": {"wind": {"speed_mps": [0, 0]}}} for a test.
    """
    cfg: dict[str, Any] = {}
    for section in SECTIONS:
        with open(config_dir / f"{section}.yaml", encoding="utf-8") as fh:
            cfg[section] = yaml.safe_load(fh)
    return deep_merge(cfg, overrides or {})


def read_config_file(name: str, config_dir: Path = CONFIG_DIR) -> dict[str, Any]:
    """One parameter file that is not part of the simulator config, e.g. `read_config_file("baselines")`.

    ALMANAC is the only component that opens configs/*.yaml (D162): DOCTRINE (`line_ahead`) and VERDICT (the contained
    rule) read their sections of configs/baselines.yaml through here instead of opening the file themselves."""
    with open(config_dir / f"{name}.yaml", encoding="utf-8") as fh:
        return yaml.safe_load(fh)


def config_hash(cfg: dict) -> str:
    """Short SHA-256 of the simulator-defining config sections (fire, units, scenario, reward, tiles).

    Recorded with sim_version in every episode header and experiment folder: if two results have the same
    sim_version but different hashes, someone changed a number without bumping the version.
    """
    blob = json.dumps({k: cfg[k] for k in SIM_SECTIONS}, sort_keys=True, default=str)
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()[:12]
