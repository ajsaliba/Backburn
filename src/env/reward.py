"""Reward per decision step (PROJECT.md §5.6, numbers decided 2026-10-14). Outcomes only — never reward activity.

Every term is first expressed in VALUE UNITS (1 = one forest cell lost), then divided by ONE constant,
so the relative sizes are explicit and can't drift apart:

    loss = Σ value(cells newly burned)          village 100 · cedar 50 · farm 20 · forest 1 · shrub 0.5 · grass 0.3
         + C_crew · (crews caught by fire)      C_crew = 5,000  (= 50 village cells: people first)
         + c_fly  · (helicopter flight minutes) c_fly  = 1      (≈ one forest cell per minute)
         − B_out  · (fire out before the limit) B_out  = 500    (= 5 village cells)
         + C_escape · (fire escaped the window) C_escape = 10,000 (contract v2, placeholder 🔴, Phase 5 calibrates)
    r = − loss / V_norm                         V_norm = 1,000

Example: one village cell burns → r = −0.1; a crew is trapped → r = −5; the fire goes out → r = +0.5;
the fire escapes → r = −10.

Escape (contract v2, team 2026-10-22): the task is INITIAL ATTACK. When a cell on the window border burns, the fire
has escaped initial attack: the episode ends (terminated) and C_escape stands for everything it will still burn
outside the window, which the simulation no longer sees. Without it, losses outside the window would be free.
"""

from __future__ import annotations


def decision_reward(
    value_lost: float,
    heli_flight_min: float,
    crews_caught: int,
    fire_out: bool,
    reward_cfg: dict,
    *,
    escaped: bool = False,
) -> tuple[float, dict]:
    """Return (reward, per-term breakdown). The breakdown (already divided by V_norm) goes into info."""
    v_norm = reward_cfg["value_norm"]
    terms = {
        "value_lost": -value_lost / v_norm,
        "heli_flight_min": -reward_cfg["heli_flight_min_cost"] * heli_flight_min / v_norm,
        "crew_caught": -reward_cfg["crew_caught_penalty"] * crews_caught / v_norm,
        "fire_out_bonus": reward_cfg["fire_out_bonus"] / v_norm if fire_out else 0.0,
        "escape": -reward_cfg["escape_penalty"] / v_norm if escaped else 0.0,
    }
    return float(sum(terms.values())), terms


def _phase5_reward(m: dict, reward_cfg: dict) -> tuple[float, dict]:
    """Phase 5 reward (D216, docs/audit/simv3/PHASE5_DECISIONS.md): outcomes only, mostly negative, in value units.

    `m` holds what happened during the decision (measured by the env, all in value units or counts):
      burned          value of cells that burned out (less the exposure already charged on them)
      put_out         value of cells water put out (charged at `put_out_fraction`, less the exposure already charged)
      exposure        village value lost to burning neighbours (`village_exposure` per 10 min, capped at the value)
      burning_min     burning cell-minutes (keeps "end the fire" pressure; far below the value lost)
      flight_min      helicopter flight minutes
      crews_caught    crews caught by the fire
      fire_out        the fire went out before the limit
      escaped         the fire escaped the window (termination)
      escape_value    max(value in the fire's projected path, escape_burned_factor × value lost so far,
                      escape_burn_on_factor × value the fire reaches before 6 h (D225))
    Same single divisor as the contract reward: r = −loss / V_norm. 6 h = truncation (no term here)."""
    v_norm, c = reward_cfg["value_norm"], reward_cfg["phase5"]
    terms = {
        "value_lost": -(m["burned"] + m["put_out"]) / v_norm,
        "village_exposure": -m["exposure"] / v_norm,
        "burning_cells": -c["burning_cell_min_cost"] * m["burning_min"] / v_norm,
        "heli_flight_min": -c["heli_flight_min_cost"] * m["flight_min"] / v_norm,
        "crew_caught": -c["crew_caught_penalty"] * m["crews_caught"] / v_norm,
        "fire_out_bonus": c["fire_out_bonus"] / v_norm if m["fire_out"] else 0.0,
        "escape": -m["escape_value"] / v_norm if m["escaped"] else 0.0,
    }
    return float(sum(terms.values())), terms
