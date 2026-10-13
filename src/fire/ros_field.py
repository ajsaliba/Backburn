"""Directional rate of spread for every cell — the "lookup table" of PROJECT.md §5.3.

Two stages:
1. `RosTable` (built once per episode config): Rothermel R0 for every
   (fuel model, moisture class, load multiplier) plus each model's wind/slope coefficients.
   This is the precomputed table. We compute it with our own NumPy Rothermel (src/fire/rothermel.py)
   instead of pyretechnics so every line is readable; tests compare it with published values.
2. `directional_ros()` (each time wind or moisture changes): for each cell, combine the wind
   and slope factors as vectors (Rothermel 1972; Finney 1998), get the head-fire ROS and
   its direction, then the ROS towards each of the 8 neighbours from an elliptical fire shape
   (Anderson 1983 length-to-breadth ratio):

       R(θ) = R_head · (1 − e) / (1 − e·cos θ),   e = sqrt(LB² − 1) / LB
"""

from __future__ import annotations

import numpy as np

from src.fire.moisture import moisture_fractions
from src.fire.rothermel import FT_TO_M, MPS_TO_FT_PER_MIN, fuel_model_from_config, rothermel
from src.fire.terrain import NEIGHBOR_BEARINGS, bearing_to_vector

FT_PER_MIN_TO_MPH = 1.0 / 88.0


class RosTable:
    """Precomputed Rothermel quantities for all fuel models used by the maps."""

    def __init__(self, fire_cfg: dict):
        constants = fire_cfg["rothermel"]
        self.fuel_keys: list[str] = list(fire_cfg["fuel_models"])
        self.categories: list[str] = [fire_cfg["fuel_models"][k]["category"] for k in self.fuel_keys]
        self.load_bins = np.array(fire_cfg["load_multipliers"], dtype=np.float64)
        self.max_lb = float(constants["max_length_to_breadth"])
        n_fuel, n_moist, n_load = len(self.fuel_keys), len(fire_cfg["moisture_classes"]), len(self.load_bins)

        self.r0 = np.zeros((n_fuel, n_moist, n_load))  # m/min
        self.wind_c = np.zeros(n_fuel)
        self.wind_b = np.zeros(n_fuel)
        self.wind_e = np.zeros(n_fuel)
        self.beta_ratio = np.zeros(n_fuel)  # at load multiplier 1
        self.slope_k = np.zeros(n_fuel)  # at load multiplier 1
        self.waf = np.array([fire_cfg["wind_adjustment"][k] for k in self.fuel_keys])
        self.burn_minutes = np.array([fire_cfg["burn_minutes"][c] for c in self.categories], dtype=np.float32)

        for f, key in enumerate(self.fuel_keys):
            fuel = fuel_model_from_config(key, fire_cfg["fuel_models"][key], constants)
            for m in range(n_moist):
                moisture = moisture_fractions(m, fire_cfg)
                for li, mult in enumerate(self.load_bins):
                    self.r0[f, m, li] = rothermel(fuel, moisture, constants, mult).r0_ft_min * FT_TO_M
            base = rothermel(fuel, moisture_fractions(0, fire_cfg), constants, 1.0)
            self.wind_c[f], self.wind_b[f], self.wind_e[f] = base.wind_c, base.wind_b, base.wind_e
            self.beta_ratio[f], self.slope_k[f] = base.beta_ratio, base.slope_k

    def fuel_index(self, key: str) -> int:
        return self.fuel_keys.index(key)


def directional_ros(
    table: RosTable,
    fuel: np.ndarray,
    load_mult: np.ndarray,
    moisture_class: int,
    wind_speed_mps: float,
    wind_from_deg: float,
    tan_slope: np.ndarray,
    upslope_deg: np.ndarray,
) -> np.ndarray:
    """ROS (m/min) towards each of the 8 neighbour directions: array [8, H, W].

    `fuel` holds fuel-model indices (−1 = non-fuel → ROS 0). `ros[k, r, c]` is the speed at
    which fire *entering* cell (r, c) travels in direction k (bearing NEIGHBOR_BEARINGS[k]).
    """
    burnable = fuel >= 0
    f = np.where(burnable, fuel, 0)

    # R0 per cell: interpolate the table along the load-multiplier axis.
    r0_by_load = table.r0[f, moisture_class, :]  # [H, W, n_load]
    lm = np.clip(load_mult, table.load_bins[0], table.load_bins[-1])
    idx = np.clip(np.searchsorted(table.load_bins, lm) - 1, 0, len(table.load_bins) - 2)
    lo, hi = table.load_bins[idx], table.load_bins[idx + 1]
    w = (lm - lo) / (hi - lo)
    r0_lo = np.take_along_axis(r0_by_load, idx[..., None], axis=-1)[..., 0]
    r0_hi = np.take_along_axis(r0_by_load, (idx + 1)[..., None], axis=-1)[..., 0]
    r0 = r0_lo * (1 - w) + r0_hi * w

    # Wind factor: 10-m wind → midflame (wind adjustment factor) → phi_w (Rothermel eq. 47).
    # Packing ratio scales with the load multiplier (depth fixed): beta = beta_1 · mult.
    beta_ratio = table.beta_ratio[f] * lm
    midflame = wind_speed_mps * table.waf[f] * MPS_TO_FT_PER_MIN
    phi_w = table.wind_c[f] * np.power(midflame, table.wind_b[f]) * beta_ratio ** (-table.wind_e[f])
    # Slope factor (eq. 51)
    phi_s = table.slope_k[f] * lm**-0.3 * tan_slope.astype(np.float64) ** 2

    # Add wind and slope as vectors. Wind blows TOWARDS wind_from + 180°.
    wind_e, wind_n = bearing_to_vector(wind_from_deg + 180.0)
    slope_e, slope_n = bearing_to_vector(upslope_deg)
    vec_e = phi_w * wind_e + phi_s * slope_e
    vec_n = phi_w * wind_n + phi_s * slope_n
    phi_eff = np.hypot(vec_e, vec_n)
    head_bearing = np.degrees(np.arctan2(vec_e, vec_n))
    r_head = r0 * (1.0 + phi_eff)

    # Effective wind speed (the wind alone that would give phi_eff) → ellipse shape.
    c_term = table.wind_c[f] * beta_ratio ** (-table.wind_e[f])
    u_eff_mph = np.power(phi_eff / c_term, 1.0 / table.wind_b[f]) * FT_PER_MIN_TO_MPH
    lb = 0.936 * np.exp(0.2566 * u_eff_mph) + 0.461 * np.exp(-0.1548 * u_eff_mph) - 0.397
    lb = np.clip(lb, 1.0, table.max_lb)
    ecc = np.sqrt(lb**2 - 1.0) / lb

    theta = np.radians(NEIGHBOR_BEARINGS[:, None, None] - head_bearing[None])
    ros = r_head[None] * (1.0 - ecc[None]) / (1.0 - ecc[None] * np.cos(theta))
    ros[:, ~burnable] = 0.0
    return ros.astype(np.float32)
