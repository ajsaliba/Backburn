"""Fuel moisture: the per-episode scenario plus the daily cycle (PROJECT.md §5.3).

Weather (temperature, humidity, sun, season) acts on fire only through fuel moisture —
that is how Rothermel's model is built. We use the Scott & Burgan (2005) standard
moisture scenarios as discrete classes ordered dry → wet (configs/fire.yaml):

    0 extreme · 1 very_dry (D1L1) · 2 dry (D2L2) · 3 moderate (D3L3) · 4 humid (D4L4)

An episode picks very_dry / dry / moderate. In the afternoon the class is one step drier,
at night one step wetter.
"""

from __future__ import annotations


def class_index(name: str, fire_cfg: dict) -> int:
    """Index of a moisture class by name, e.g. "dry" → 2."""
    names = [c["name"] for c in fire_cfg["moisture_classes"]]
    return names.index(name)


def in_hours(hour: float, window: list[float]) -> bool:
    """True if `hour` (0-24) lies in [start, end), handling windows that wrap midnight."""
    start, end = window
    hour = hour % 24.0
    return start <= hour < end if start < end else (hour >= start or hour < end)


def class_at(base_class: int, hour: float, fire_cfg: dict) -> int:
    """Moisture class active at local `hour` for an episode whose scenario is `base_class`."""
    cycle = fire_cfg["daily_cycle"]
    shift = 0
    if in_hours(hour, cycle["afternoon_hours"]):
        shift = -1  # drier
    elif in_hours(hour, cycle["night_hours"]):
        shift = +1  # wetter
    return min(max(base_class + shift, 0), len(fire_cfg["moisture_classes"]) - 1)


def moisture_fractions(class_idx: int, fire_cfg: dict) -> tuple[float, float, float, float]:
    """(1-h, 10-h, 100-h dead, live) moisture as fractions for Rothermel."""
    spec = fire_cfg["moisture_classes"][class_idx]
    d1, d10, d100 = spec["dead"]
    return d1 / 100.0, d10 / 100.0, d100 / 100.0, spec["live"] / 100.0
