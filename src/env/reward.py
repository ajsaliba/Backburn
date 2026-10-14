"""Reward per decision step (PROJECT.md §5.6, numbers decided 2026-10-14). Outcomes only — never reward activity.

Every term is first expressed in VALUE UNITS (1 = one forest cell lost), then divided by ONE constant,
so the relative sizes are explicit and can't drift apart:

    loss = Σ value(cells newly burned)          village 100 · cedar 50 · farm 20 · forest 1 · shrub 0.5 · grass 0.3
         + C_crew · (crews caught by fire)      C_crew = 5,000  (= 50 village cells: people first)
         + c_fly  · (helicopter flight minutes) c_fly  = 1      (≈ one forest cell per minute)
         − B_out  · (fire out before the limit) B_out  = 500    (= 5 village cells)
    r = − loss / V_norm                         V_norm = 1,000

Example: one village cell burns → r = −0.1; a crew is trapped → r = −5; the fire goes out → r = +0.5.
"""

from __future__ import annotations


def decision_reward(
    value_lost: float, heli_flight_min: float, crews_caught: int, fire_out: bool, reward_cfg: dict
) -> tuple[float, dict]:
    """Return (reward, per-term breakdown). The breakdown (already divided by V_norm) goes into info."""
    v_norm = reward_cfg["value_norm"]
    terms = {
        "value_lost": -value_lost / v_norm,
        "heli_flight_min": -reward_cfg["heli_flight_min_cost"] * heli_flight_min / v_norm,
        "crew_caught": -reward_cfg["crew_caught_penalty"] * crews_caught / v_norm,
        "fire_out_bonus": reward_cfg["fire_out_bonus"] / v_norm if fire_out else 0.0,
    }
    return float(sum(terms.values())), terms
