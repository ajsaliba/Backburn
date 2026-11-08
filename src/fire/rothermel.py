"""Rothermel (1972) surface fire rate of spread, written out equation by equation.

Sources: Rothermel, R.C. (1972) INT-115; Albini (1976) INT-30; Andrews (2018) RMRS-GTR-371,
which lists every equation used here. Computed in the published US units (lb, ft, BTU, min)
and converted to metres per minute only at the very end (×0.3048), so each line can be
checked against the paper.

The expensive part (everything that does not depend on wind or slope) is computed once per
(fuel model, moisture class, load multiplier) and stored in `RosTable`. Per cell we then only
need two cheap closed-form factors: phi_w (wind) and phi_s (slope):

    R = R0 * (1 + phi_w + phi_s)          Rothermel (1972) eq. 52
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

FT_TO_M = 0.3048
TONS_PER_ACRE_TO_LB_PER_FT2 = 2000.0 / 43560.0  # 0.0459137
MPS_TO_FT_PER_MIN = 196.850394


@dataclass(frozen=True)
class FuelModel:
    """One Anderson (1982) fuel model. Loads in lb/ft², SAV in 1/ft, depth in ft, Mx as fraction."""

    key: str
    category: str
    loads: tuple[float, float, float, float]  # 1-h, 10-h, 100-h dead, live
    savs: tuple[float, float, float, float]
    depth_ft: float
    mx_dead: float


@dataclass(frozen=True)
class RothermelResult:
    """No-wind, no-slope spread rate plus the coefficients needed for wind and slope."""

    r0_ft_min: float  # R0, no-wind no-slope ROS
    reaction_intensity: float  # I_R, BTU/ft²/min
    sigma: float  # characteristic surface-area-to-volume ratio of the fuel bed, 1/ft
    beta: float  # packing ratio
    beta_ratio: float  # beta / beta_op
    wind_c: float  # C in phi_w = C * U^B * (beta/beta_op)^-E
    wind_b: float
    wind_e: float
    slope_k: float  # phi_s = slope_k * tan(slope)^2

    def phi_wind(self, midflame_ft_min: np.ndarray | float) -> np.ndarray | float:
        """Wind factor phi_w (eq. 47) for a midflame wind speed in ft/min."""
        return self.wind_c * np.power(midflame_ft_min, self.wind_b) * self.beta_ratio ** (-self.wind_e)

    def effective_wind_ft_min(self, phi_e: np.ndarray | float) -> np.ndarray | float:
        """Invert phi_w: the wind speed that alone would give the combined factor phi_e."""
        return np.power(
            np.asarray(phi_e) / (self.wind_c * self.beta_ratio ** (-self.wind_e)), 1.0 / self.wind_b
        )


def fuel_model_from_config(key: str, spec: dict, constants: dict) -> FuelModel:
    """Build a FuelModel from configs/fire.yaml (tons/acre → lb/ft², % → fraction)."""
    loads = tuple(
        spec[name] * TONS_PER_ACRE_TO_LB_PER_FT2 for name in ("load_1h", "load_10h", "load_100h", "load_live")
    )
    savs = (
        float(spec["sav_1h"]),
        float(constants["sav_10h"]),
        float(constants["sav_100h"]),
        float(spec["sav_live"]),
    )
    return FuelModel(key, spec["category"], loads, savs, float(spec["depth_ft"]), spec["mx_dead"] / 100.0)


def rothermel(
    fuel: FuelModel,
    moisture: tuple[float, float, float, float],
    constants: dict,
    load_multiplier: float = 1.0,
) -> RothermelResult:
    """Rothermel (1972) for one fuel model and one moisture set (fractions: 1h, 10h, 100h, live).

    Size classes i = (1h, 10h, 100h) are "dead", class 3 is "live". Classes with zero load
    are ignored. `load_multiplier` scales every load (map variation: denser/sparser fuel)
    with the depth unchanged, so the packing ratio changes as it would in reality.
    """
    rho_p = constants["particle_density_lb_ft3"]  # oven-dry particle density, 32 lb/ft³
    heat = constants["heat_content_btu_lb"]  # h, 8000 BTU/lb
    s_t = constants["total_mineral"]  # S_T, 0.0555
    s_e = constants["effective_mineral"]  # S_e, 0.010

    w0 = np.array(fuel.loads) * load_multiplier  # oven-dry loads, lb/ft²
    sav = np.array(fuel.savs)  # sigma per class, 1/ft
    m_f = np.array(moisture)  # moisture content, fraction
    is_dead = np.array([True, True, True, False])
    present = w0 > 0

    # Surface area per class and weighting factors (eqs. 53-57)
    area = np.where(present, sav * w0 / rho_p, 0.0)
    area_dead, area_live = area[is_dead].sum(), area[~is_dead].sum()
    area_total = area_dead + area_live
    f_ij = np.where(is_dead, area / max(area_dead, 1e-12), area / max(area_live, 1e-12))
    f_dead, f_live = area_dead / area_total, area_live / area_total

    # Characteristic SAV of the fuel bed (eq. 72)
    sigma_dead = (f_ij * sav)[is_dead].sum()
    sigma_live = (f_ij * sav)[~is_dead].sum()
    sigma = f_dead * sigma_dead + f_live * sigma_live

    # Packing ratio and optimum packing ratio (eqs. 40, 69, 37)
    rho_b = w0.sum() / fuel.depth_ft  # bulk density, lb/ft³
    beta = rho_b / rho_p
    beta_op = 3.348 * sigma**-0.8189
    beta_ratio = beta / beta_op

    # Optimum reaction velocity Gamma' (eqs. 68, 70, 38), 1/min
    gamma_max = sigma**1.5 / (495.0 + 0.0594 * sigma**1.5)
    a_exp = 133.0 * sigma**-0.7913
    gamma = gamma_max * beta_ratio**a_exp * np.exp(a_exp * (1.0 - beta_ratio))

    # Net fuel load per category (eq. 24, Rothermel's area weighting)
    wn = w0 * (1.0 - s_t)
    wn_dead = (f_ij * wn)[is_dead].sum()
    wn_live = (f_ij * wn)[~is_dead].sum()

    # Moisture of extinction of live fuel (Albini 1976 eqs. 88-89)
    mx_dead = fuel.mx_dead
    mx_live = mx_dead
    if area_live > 0:
        dead_fine = w0[is_dead] * np.exp(-138.0 / sav[is_dead])
        live_fine = w0[~is_dead] * np.exp(-500.0 / sav[~is_dead])
        w_ratio = dead_fine.sum() / max(live_fine.sum(), 1e-12)
        m_dead_fine = (dead_fine * m_f[is_dead]).sum() / max(dead_fine.sum(), 1e-12)
        mx_live = max(2.9 * w_ratio * (1.0 - m_dead_fine / mx_dead) - 0.226, mx_dead)

    # Moisture damping coefficient per category (eq. 29)
    def moisture_damping(m: float, m_x: float) -> float:
        r = min(m / m_x, 1.0)
        return 1.0 - 2.59 * r + 5.11 * r**2 - 3.52 * r**3

    m_dead = (f_ij * m_f)[is_dead].sum()
    m_live = (f_ij * m_f)[~is_dead].sum()
    eta_m_dead = moisture_damping(m_dead, mx_dead)
    eta_m_live = moisture_damping(m_live, mx_live) if area_live > 0 else 0.0

    # Mineral damping coefficient (eq. 30)
    eta_s = min(0.174 * s_e**-0.19, 1.0)

    # Reaction intensity (eq. 27), BTU/ft²/min
    i_r = gamma * heat * eta_s * (wn_dead * eta_m_dead + wn_live * eta_m_live)

    # Propagating flux ratio (eq. 42)
    xi = np.exp((0.792 + 0.681 * sigma**0.5) * (beta + 0.1)) / (192.0 + 0.2595 * sigma)

    # Heat sink: bulk density × effective heating number × heat of pre-ignition (eqs. 14, 12)
    q_ig = 250.0 + 1116.0 * m_f
    eps = np.where(present, np.exp(-138.0 / sav), 0.0)
    sink_dead = (f_ij * eps * q_ig)[is_dead].sum()
    sink_live = (f_ij * eps * q_ig)[~is_dead].sum()
    heat_sink = rho_b * (f_dead * sink_dead + f_live * sink_live)

    r0 = i_r * xi / heat_sink  # eq. 52 with phi_w = phi_s = 0, ft/min

    # Wind and slope coefficients (eqs. 47-51)
    wind_c = 7.47 * np.exp(-0.133 * sigma**0.55)
    wind_b = 0.02526 * sigma**0.54
    wind_e = 0.715 * np.exp(-3.59e-4 * sigma)
    slope_k = 5.275 * beta**-0.3

    return RothermelResult(
        r0_ft_min=float(max(r0, 0.0)),
        reaction_intensity=float(i_r),
        sigma=float(sigma),
        beta=float(beta),
        beta_ratio=float(beta_ratio),
        wind_c=float(wind_c),
        wind_b=float(wind_b),
        wind_e=float(wind_e),
        slope_k=float(slope_k),
    )


def ros_m_per_min(result: RothermelResult, midflame_mps: float, tan_slope: float = 0.0) -> float:
    """Head-fire ROS in m/min for wind and slope in the SAME direction (convenience for tests)."""
    phi_w = result.phi_wind(midflame_mps * MPS_TO_FT_PER_MIN) if midflame_mps > 0 else 0.0
    phi_s = result.slope_k * tan_slope**2
    return result.r0_ft_min * (1.0 + phi_w + phi_s) * FT_TO_M
