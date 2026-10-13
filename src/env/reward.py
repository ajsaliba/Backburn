"""Reward per decision step (PROJECT.md §5.6). Outcomes only — never reward activity.

r = − Σ value(cells newly burned) / V_norm      what we lost, value-weighted
    − 0.001 · helicopter flight minutes         don't waste flights
    − 10 · (crews caught by fire)               never trap a crew
    + 5 · (fire out before the time limit)      containment bonus
"""

from __future__ import annotations


def decision_reward(
    value_lost: float, heli_flight_min: float, crews_caught: int, fire_out: bool, reward_cfg: dict
) -> tuple[float, dict]:
    """Return (reward, per-term breakdown) — the breakdown goes into info for debugging/plots."""
    terms = {
        "value_lost": -value_lost / reward_cfg["value_norm"],
        "heli_flight_min": -reward_cfg["heli_flight_min_cost"] * heli_flight_min,
        "crew_caught": -reward_cfg["crew_caught_penalty"] * crews_caught,
        "fire_out_bonus": reward_cfg["fire_out_bonus"] if fire_out else 0.0,
    }
    return float(sum(terms.values())), terms
