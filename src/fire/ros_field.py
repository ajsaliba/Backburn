"""Directional rate of spread for every cell — the "lookup table" of PROJECT.md §5.3.

Two stages:
1. `RosTable` (built once per episode config): Rothermel R0 for every
   (fuel model, moisture class, load multiplier) plus each model's wind/slope coefficients.
   This is the precomputed table. We compute it with our own NumPy Rothermel (src/fire/rothermel.py)
   instead of pyretechnics so every line is readable; tests compare it with published values.
2. `directional_ros()` (each time wind or moisture changes): for each cell, combine the wind
   and slope factors as vectors (Rothermel 1972; Finney 1998), get the head-fire ROS and
   its direction, then the ROS towards each spread direction (8 grid + 8 knight neighbours with
   `spread.neighbours: 16`, decision S2) from an elliptical fire shape (Anderson 1983 length-to-breadth ratio):

       R(θ) = R_head · (1 − e) / (1 − e·cos θ),   e = sqrt(LB² − 1) / LB

Two additions from the 2026-10-14 fix round (all numbers in configs/fire.yaml, 🔴):
- caps: tan(slope) is clipped to `caps.max_tan_slope` before the slope factor, and every ROS is clipped
  to `caps.max_ros_m_min` at the end (after the crown rule). Rothermel's equations were fitted on gentle
  lab slopes; tan² on 50°+ DEM slopes produced 300+ m/min runs.
- crown-fire proxy (Rothermel 1991): in conifer-eligible cells, when the current moisture class is very
  dry (or drier) and the 10-m wind ≥ `crown.min_wind_mps`, the head ROS becomes at least
  3.34 × the FM10 surface ROS computed with midflame wind = 0.4 × the 10-m wind (flat ground).
"""

from __future__ import annotations

import numpy as np

from src.fire.moisture import moisture_fractions
from src.fire.rothermel import FT_TO_M, MPS_TO_FT_PER_MIN, fuel_model_from_config, rothermel
from src.fire.terrain import bearing_to_vector, neighbourhood

FT_PER_MIN_TO_MPH = 1.0 / 88.0
BTU_PER_FT2_TO_KJ_PER_M2 = 11.3565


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
        # Heat released per m² while the flaming front passes, I_R × t_r (Anderson 1969: t_r = 384 / sigma min), kJ/m².
        # Fireline intensity is this × the spread rate; only the unit scripts read it (it does not change the spread).
        self.flaming_heat_kj_m2 = np.zeros((n_fuel, n_moist, n_load))
        residence = float(fire_cfg["fireline"]["residence_time_min_ft"])
        self.wind_c = np.zeros(n_fuel)
        self.wind_b = np.zeros(n_fuel)
        self.wind_e = np.zeros(n_fuel)
        self.beta_ratio = np.zeros(n_fuel)  # at load multiplier 1
        self.slope_k = np.zeros(n_fuel)  # at load multiplier 1
        # D215 (Phase 5): the wind adjustment factor applies to the 20-ft wind, as in BehavePlus and our crown proxy;
        # `waf` is the factor on the 10-m wind the env holds (= WAF / wind_10m_to_20ft). Before, the 10-m wind went
        # straight into the WAF and surface fires ran 10–31 % faster than BehavePlus (AUDIT_SPEED_2026-11-24 §A).
        to_20ft = float(fire_cfg["wind_adjustment_reference"]["wind_10m_to_20ft"])
        self.waf = np.array([fire_cfg["wind_adjustment"][k] for k in self.fuel_keys]) / to_20ft
        self.burn_minutes = np.array([fire_cfg["burn_minutes"][c] for c in self.categories], dtype=np.float32)
        # S10: how long past its flaming time a cell may keep burning to feed a slow front, per fuel category.
        cap = fire_cfg["spread"]["max_edge_burn_min"]
        self.max_edge_burn = np.array([cap[c] for c in self.categories], dtype=np.float32)
        # Spread directions (8 or 16): the ROS field has one layer per direction, in terrain.NEIGHBORS order.
        _, self.bearings, _, _ = neighbourhood(int(fire_cfg["spread"]["neighbours"]))
        self.moisture_names = [c["name"] for c in fire_cfg["moisture_classes"]]
        self.caps = fire_cfg["caps"]
        self.crown = fire_cfg["crown"]
        # Fuels that can carry a crown fire (by category, e.g. forest) and the reference model (FM10).
        self.crown_eligible = np.array([c in self.crown["categories"] for c in self.categories])

        for f, key in enumerate(self.fuel_keys):
            fuel = fuel_model_from_config(key, fire_cfg["fuel_models"][key], constants)
            for m in range(n_moist):
                moisture = moisture_fractions(m, fire_cfg)
                for li, mult in enumerate(self.load_bins):
                    result = rothermel(fuel, moisture, constants, mult)
                    self.r0[f, m, li] = result.r0_ft_min * FT_TO_M
                    self.flaming_heat_kj_m2[f, m, li] = (
                        result.reaction_intensity * residence / result.sigma * BTU_PER_FT2_TO_KJ_PER_M2
                    )
            base = rothermel(fuel, moisture_fractions(0, fire_cfg), constants, 1.0)
            self.wind_c[f], self.wind_b[f], self.wind_e[f] = base.wind_c, base.wind_b, base.wind_e
            self.beta_ratio[f], self.slope_k[f] = base.beta_ratio, base.slope_k

    def fuel_index(self, key: str) -> int:
        """Position of a fuel model (e.g. "FM10") in the table."""
        return self.fuel_keys.index(key)

    def crown_ros(self, moisture_class: int, wind_speed_mps: float) -> float:
        """Rothermel (1991) crown ROS proxy in m/min: ros_factor × FM10 surface ROS on flat ground
        with midflame wind = midflame_factor × the 20-ft wind (= 10-m wind / wind_10m_to_20ft),
        standard fuel load (multiplier 1)."""
        f = self.fuel_index(self.crown["reference_fuel"])
        load_1 = int(np.argmin(np.abs(self.load_bins - 1.0)))
        wind_20ft = wind_speed_mps / self.crown["wind_10m_to_20ft"]
        midflame = self.crown["midflame_factor"] * wind_20ft * MPS_TO_FT_PER_MIN
        phi_w = self.wind_c[f] * midflame ** self.wind_b[f] * self.beta_ratio[f] ** (-self.wind_e[f])
        return float(self.crown["ros_factor"] * self.r0[f, moisture_class, load_1] * (1.0 + phi_w))

    def crown_active(self, fuel: np.ndarray, moisture_class: int, wind_speed_mps: float) -> np.ndarray:
        """Boolean [H, W]: cells where the crown-fire proxy applies right now."""
        cfg = self.crown
        dry_enough = moisture_class <= self.moisture_names.index(cfg["max_moisture_class"])
        if not (cfg["enabled"] and dry_enough and wind_speed_mps >= cfg["min_wind_mps"]):
            return np.zeros(fuel.shape, dtype=bool)
        return (fuel >= 0) & self.crown_eligible[np.maximum(fuel, 0)]

    def flaming_heat(self, fuel: np.ndarray, load_mult: np.ndarray, moisture_class: int) -> np.ndarray:
        """Heat released per m² by the flaming front, kJ/m², per cell [H, W] (0 on non-fuel cells)."""
        burnable = fuel >= 0
        heat = _by_load(
            self, self.flaming_heat_kj_m2[np.where(burnable, fuel, 0), moisture_class, :], load_mult
        )
        return np.where(burnable, heat, 0.0)


def _by_load(table: RosTable, by_load: np.ndarray, load_mult: np.ndarray) -> np.ndarray:
    """Interpolate a table layer [H, W, n_load] along the load-multiplier axis, per cell."""
    lm = np.clip(load_mult, table.load_bins[0], table.load_bins[-1])
    idx = np.clip(np.searchsorted(table.load_bins, lm) - 1, 0, len(table.load_bins) - 2)
    lo, hi = table.load_bins[idx], table.load_bins[idx + 1]
    w = (lm - lo) / (hi - lo)
    low = np.take_along_axis(by_load, idx[..., None], axis=-1)[..., 0]
    high = np.take_along_axis(by_load, (idx + 1)[..., None], axis=-1)[..., 0]
    return low * (1 - w) + high * w


def directional_ros(
    table: RosTable,
    fuel: np.ndarray,
    load_mult: np.ndarray,
    moisture_class: int,
    wind_speed_mps: float,
    wind_from_deg: float,
    tan_slope: np.ndarray,
    upslope_deg: np.ndarray,
    return_crown: bool = False,
) -> np.ndarray | tuple[np.ndarray, np.ndarray]:
    """ROS (m/min) towards each spread direction: array [n, H, W], n = `spread.neighbours` (8 or 16).

    `fuel` holds fuel-model indices (−1 = non-fuel → ROS 0). `ros[k, r, c]` is the speed at
    which fire *entering* cell (r, c) travels in direction k (bearing `table.bearings[k]`).
    With `return_crown=True` also returns the boolean crown-proxy mask (debug / viewer tint / spotting).
    """
    burnable = fuel >= 0
    f = np.where(burnable, fuel, 0)

    # R0 per cell: interpolate the table along the load-multiplier axis.
    lm = np.clip(load_mult, table.load_bins[0], table.load_bins[-1])
    r0 = _by_load(table, table.r0[f, moisture_class, :], load_mult)

    # Wind factor: 10-m wind → midflame (wind adjustment factor) → phi_w (Rothermel eq. 47).
    # Packing ratio scales with the load multiplier (depth fixed): beta = beta_1 · mult.
    beta_ratio = table.beta_ratio[f] * lm
    midflame = wind_speed_mps * table.waf[f] * MPS_TO_FT_PER_MIN
    phi_w = table.wind_c[f] * np.power(midflame, table.wind_b[f]) * beta_ratio ** (-table.wind_e[f])
    # Slope factor (eq. 51), with tan θ capped (caps.max_tan_slope).
    tan_capped = np.minimum(tan_slope.astype(np.float64), table.caps["max_tan_slope"])
    phi_s = table.slope_k[f] * lm**-0.3 * tan_capped**2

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

    # Crown-fire proxy: the head runs at least at the crown rate; the ellipse shape is kept.
    crown = table.crown_active(fuel, moisture_class, wind_speed_mps)
    if crown.any():
        r_head = np.where(crown, np.maximum(r_head, table.crown_ros(moisture_class, wind_speed_mps)), r_head)
    # Cap the HEAD before the ellipse, so a capped fire's flanks and back are scaled down with it.
    r_head = np.minimum(r_head, table.caps["max_ros_m_min"])

    # Ellipse → the n directions in float32 (Phase 1b speed-up): these [n, H, W] arrays are most of this function's
    # time, and the result is stored as float32 anyway. The per-cell physics above stays float64.
    # float32 keeps ~7 significant digits: ROS changes by <= 7e-6 relative (measured 2026-10-21, 7.9 -> 5.4 ms per call).
    theta = np.radians(
        table.bearings.astype(np.float32)[:, None, None] - head_bearing.astype(np.float32)[None]
    )
    ecc32 = ecc.astype(np.float32)[None]
    ros = r_head.astype(np.float32)[None] * (1.0 - ecc32) / (1.0 - ecc32 * np.cos(theta))
    ros = np.minimum(ros, np.float32(table.caps["max_ros_m_min"]))  # guard (the head cap above already holds)
    ros[:, ~burnable] = 0.0
    return (ros, crown) if return_crown else ros
