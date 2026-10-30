"""Which units an episode has (SIM-V2 Phase 4c, D99/D100).

The action space always has the 13 slots of the contract layout (heli ×3, engine ×4, hand crew ×3, drone ×3,
`src/contract.py` FLEET_SLOTS); an episode's fleet says how many of each type are really there. The rest of the slots
are absent: masked to one no-op action, all-zero status block. Keeping the shape fixed lets one policy train on
every fleet size.

Where an episode's fleet comes from (first match wins):
1. `--fleet 3,4,3,3` on an episode script → `units.fleet_override` (or `WildfireEnv(fleet=...)`): hand-picked,
   also over a set's fleet. It goes through the config so worker processes get it and the run's config_hash
   records it;
2. the `fleet` of a frozen-set entry (the v1 sets say heli 2 · crew 2 · drone 2);
3. `scenario.fleet_sampler` when enabled (training: a random fleet per episode);
4. `units.fleet` in configs (default 2 · 2 · 0 · 2 = the v1 fleet, no hand crews).
"""

from __future__ import annotations

import argparse

import numpy as np

from src.contract import FLEET_SLOTS, UNIT_TYPE_NAMES, UnitType

# Names accepted in configs, sets and on the command line; "crew" is the v1 name of an engine.
NAME_TO_TYPE = {name: UnitType(i) for i, name in enumerate(UNIT_TYPE_NAMES)} | {"crew": UnitType.ENGINE}


def parse_fleet(value) -> dict[str, int]:
    """A fleet as {type name: count} (v2 names, every type present) from any of the accepted forms.

    "3,4,3,3" (heli, engine, handcrew, drone) · {"heli": 2, "crew": 2} · ["heli", "heli", "crew", ...] (v1 list).
    """
    counts = {name: 0 for name in UNIT_TYPE_NAMES}
    if isinstance(value, str):
        parts = [int(p) for p in value.split(",")]
        if len(parts) != len(UNIT_TYPE_NAMES):
            raise ValueError(
                f"--fleet needs {len(UNIT_TYPE_NAMES)} numbers (heli,engine,handcrew,drone), got {value!r}"
            )
        counts = dict(zip(UNIT_TYPE_NAMES, parts, strict=True))
    elif isinstance(value, dict):
        for name, n in value.items():
            counts[UNIT_TYPE_NAMES[NAME_TO_TYPE[name]]] += int(n)
    else:
        for name in value:
            counts[UNIT_TYPE_NAMES[NAME_TO_TYPE[name]]] += 1
    for name, n in counts.items():
        n_max = FLEET_SLOTS[NAME_TO_TYPE[name]]
        if not 0 <= n <= n_max:
            raise ValueError(f"{name}: {n} units, the fleet allows 0-{n_max} (D99)")
    return counts


def fleet_types(fleet: dict[str, int]) -> dict[UnitType, int]:
    return {NAME_TO_TYPE[name]: n for name, n in fleet.items()}


def sample_fleet(sampler_cfg: dict, rng: np.random.Generator) -> dict[str, int]:
    """A random fleet: each type uniform in its [lo, hi] range (scenario.fleet_sampler)."""
    return parse_fleet(
        {name: int(rng.integers(lo, hi + 1)) for name, (lo, hi) in sampler_cfg["counts"].items()}
    )


def fleet_label(fleet: dict[str, int]) -> str:
    """'2,2,0,2' — the --fleet form, used in run ids and reports."""
    return ",".join(str(fleet[name]) for name in UNIT_TYPE_NAMES)


def fleet_override(value: str | None) -> dict:
    """Config overrides for --fleet (empty without it)."""
    return {"units": {"fleet_override": fleet_label(parse_fleet(value))}} if value else {}


def add_fleet_argument(parser: argparse.ArgumentParser) -> None:
    """The shared --fleet option of every episode script."""
    parser.add_argument(
        "--fleet",
        default=None,
        help="hand-picked fleet 'heli,engine,handcrew,drone', e.g. 3,4,3,3 (max 3,4,3,3; default: the "
        "set's fleet or units.fleet)",
    )
