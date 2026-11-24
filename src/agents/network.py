"""The commander's eyes: turn the observation (grid + vec) into one feature vector for the actor and the critic.

    grid [14, N, N] ─ conv 3×3 ─ ReLU ─ conv k=s=N/8 ─ ReLU → [c, 8, 8] ┐
    vec → current order of each of the 13 slots → one-hot   [13, 8, 8] ┴ concat [c+13, 8, 8] ─ flatten ─ Linear ─ ReLU ┐
    vec  [V]        ─ Linear ─ ReLU ──────────────────────────────────────────────────────────────────────────────────┴ concat

Why this shape:
- The first 3×3 convolution sees the local fire-front shape (burning next to unburned, slope, wet cells) at full detail.
- The second convolution has kernel = stride = one sector (N / 8 pooled cells, 12 at W 192), so each output cell reads
  exactly ONE of the 64 sectors the actions point at. Sector i of the action and cell i of this map talk about the same
  piece of ground, which makes "send heli 1 to sector 27" easy for the next layers to learn.
- The order map (D209): a unit keeps its job (a crew its line, a drone its lanes) only while the commander repeats its
  (sector, mode); any change re-plans it (Phase 4e). In `vec` the current sector is one scalar (sector / 63), so
  "repeat the order" would mean decoding 17 vs 18 from 0.270 vs 0.286. Here the sector is decoded once, exactly, and
  drawn as a 1 in that slot's channel at that sector's cell, next to the fire features of the same sector.
  Absent slots (all-zero block) draw nothing. No weights: the map is a fixed function of the observation.
- `vec` (time, wind, every unit's status, water, position, mode) is small and already scaled, so one layer is enough.

SB3 builds the actor head (26 masked categoricals) and the critic head (V(s)) on top of these features.

`_KeepOrderPolicy` (D209) adds one learned number per slot to the actor: logit(sector) += w_slot when the sector is the
one the unit already holds. Measured 2026-11-20 (synthetic map, 1,200 `nearest` samples): the teacher repeats a present
unit's sector in 84 % of decisions, but BC repeated it in ~12 %, with or without the order map. The map's 13 × 64
one-hot squeezes through the dense layers, so "same sector as now" is a 64 × 64 identity the heads would have to learn
per slot. With the bonus, "keep" is one weight per slot, trained by BC and PPO. It starts at
`network.keep_bonus_init` (4.0 🟡): BC alone moves a weight only ~0.01 (Adam steps ≈ the learning rate), and on held-out
samples w0 = 0 / 2 / 4 / 6 gave keep agreement 0.13 / 0.79 / 0.92 / 1.00 (held-out loss 39.3 / 22.6 / 15.8 / 14.2);
6 never moves a unit the teacher kept, which leaves PPO little to explore, so 4. With all other logits equal, w = 4
gives the current sector e^4 / (e^4 + 63) ≈ 46 % before the network adds its own preference.
"""

from __future__ import annotations

import gymnasium as gym
import torch
from sb3_contrib.common.maskable.policies import MaskableActorCriticPolicy
from stable_baselines3.common.torch_layers import BaseFeaturesExtractor
from torch import nn

from src.contract import N_SLOTS, SECTORS_PER_SIDE, VEC_GLOBAL_FIELDS, VEC_UNIT_FIELDS

_N_SECTORS = SECTORS_PER_SIDE * SECTORS_PER_SIDE  # 64, the action's sectors (contract N_SECTORS)


def _slot_field_indices(field: str) -> list[int]:
    """Position in `vec` of one per-slot field for each of the N_SLOTS slots (layout from the contract)."""
    start, width = len(VEC_GLOBAL_FIELDS), len(VEC_UNIT_FIELDS)
    return [start + slot * width + VEC_UNIT_FIELDS.index(field) for slot in range(N_SLOTS)]


def _current_orders(vec: torch.Tensor) -> tuple[torch.Tensor, torch.Tensor]:
    """(sector [batch, N_SLOTS] long, present [batch, N_SLOTS] 0/1) of every slot, decoded from `vec`.

    The sector is stored as sector / 63, so × 63 and rounding gives it back exactly. A present unit has exactly one
    status flag set; an absent slot's block is all zeros (contract v2)."""
    sector_idx = _slot_field_indices("sector")
    status_idx = [_slot_field_indices(f) for f in VEC_UNIT_FIELDS if f.startswith("status_")]
    sector = (vec[:, sector_idx] * (_N_SECTORS - 1)).round().long().clamp(0, _N_SECTORS - 1)
    present = sum(vec[:, idx] for idx in status_idx).clamp(0.0, 1.0)
    return sector, present


class SectorCNN(BaseFeaturesExtractor):
    """Feature extractor for the Dict observation {"grid", "vec"}; sizes come from configs/training.yaml `network`."""

    def __init__(
        self,
        observation_space: gym.spaces.Dict,
        conv_channels: int,
        sector_channels: int,
        grid_features: int,
        vec_features: int,
    ):
        super().__init__(observation_space, features_dim=grid_features + vec_features)
        n_channels, side, _ = observation_space["grid"].shape
        if side % SECTORS_PER_SIDE:
            raise ValueError(f"grid side {side} is not a multiple of {SECTORS_PER_SIDE} sectors")
        n_vec = observation_space["vec"].shape[0]
        if n_vec != len(VEC_GLOBAL_FIELDS) + N_SLOTS * len(VEC_UNIT_FIELDS):
            raise ValueError(f"vec has {n_vec} values, the contract layout for {N_SLOTS} slots differs")
        sector = side // SECTORS_PER_SIDE  # pooled cells per sector side (12 at W 192)
        self.grid_net = nn.Sequential(  # → [c, 8, 8], one cell per action sector
            nn.Conv2d(n_channels, conv_channels, kernel_size=3, padding=1),
            nn.ReLU(),
            nn.Conv2d(conv_channels, sector_channels, kernel_size=sector, stride=sector),
            nn.ReLU(),
        )
        self._sector_net = nn.Sequential(  # fire features + order map of every sector → grid_features
            nn.Flatten(),
            nn.Linear((sector_channels + N_SLOTS) * _N_SECTORS, grid_features),
            nn.ReLU(),
        )
        self.vec_net = nn.Sequential(nn.Linear(n_vec, vec_features), nn.ReLU())

    def _order_map(self, vec: torch.Tensor) -> torch.Tensor:
        """[batch, N_SLOTS, 8, 8]: 1 at the sector each present unit is currently ordered to, 0 elsewhere."""
        sector, present = _current_orders(vec)
        one_hot = nn.functional.one_hot(sector, _N_SECTORS).to(vec.dtype) * present.unsqueeze(-1)
        return one_hot.view(
            -1, N_SLOTS, SECTORS_PER_SIDE, SECTORS_PER_SIDE
        )  # sector id is row-major, like the map

    def forward(self, observations: dict[str, torch.Tensor]) -> torch.Tensor:
        """[batch, grid_features + vec_features]."""
        vec = observations["vec"]
        sectors = torch.cat([self.grid_net(observations["grid"]), self._order_map(vec)], dim=1)
        return torch.cat([self._sector_net(sectors), self.vec_net(vec)], dim=1)


class _KeepOrderPolicy(MaskableActorCriticPolicy):
    """MaskablePPO's policy + a learned "keep the current sector" bonus per slot on the actor's sector logits (D209).

    Same networks as `MultiInputPolicy`; only the three methods that build the action distribution are overridden,
    because SB3's `_get_action_dist_from_latent` sees the latent features, not the observation the bonus needs."""

    def __init__(self, *args, keep_bonus_init: float = 0.0, **kwargs):
        self._keep_bonus_init = float(keep_bonus_init)  # read by _build, which the parent __init__ calls
        super().__init__(*args, **kwargs)

    def _get_constructor_parameters(self) -> dict:
        """Saved into model.zip so a reloaded policy is built the same way (the weights come from the file)."""
        return {**super()._get_constructor_parameters(), "keep_bonus_init": self._keep_bonus_init}

    def _build(self, lr_schedule) -> None:
        """Create the per-slot weights before SB3 builds the optimizer, so they are trained with everything else."""
        self._keep_weight = nn.Parameter(
            torch.full((N_SLOTS,), self._keep_bonus_init)
        )  # 0 = the plain policy
        nvec = [int(n) for n in self.action_space.nvec]
        if len(nvec) != 2 * N_SLOTS:
            raise ValueError(f"action has {len(nvec)} dims, expected (sector, mode) for {N_SLOTS} slots")
        starts = [sum(nvec[:i]) for i in range(len(nvec))]  # first logit of every action dim
        self.register_buffer("_sector_logit_start", torch.tensor(starts[0::2]), persistent=False)
        self._n_logits = sum(nvec)
        super()._build(lr_schedule)

    def _keep_bonus(self, obs: dict[str, torch.Tensor]) -> torch.Tensor:
        """[batch, 875] zeros except w_slot at each present unit's current sector logit."""
        sector, present = _current_orders(obs["vec"].float())
        bonus = torch.zeros((sector.shape[0], self._n_logits), device=sector.device)
        return bonus.scatter_add(1, self._sector_logit_start + sector, present * self._keep_weight)

    def _distribution(self, latent_pi, obs, action_masks):
        """Logits = action_net(latent) + keep bonus, then the env's mask."""
        logits = self.action_net(latent_pi) + self._keep_bonus(obs)
        distribution = self.action_dist.proba_distribution(action_logits=logits)
        if action_masks is not None:
            distribution.apply_masking(action_masks)
        return distribution

    def _latents(self, obs):
        """(latent_pi, latent_vf) as MaskableActorCriticPolicy computes them, shared or separate CNNs."""
        features = self.extract_features(obs)
        if self.share_features_extractor:
            return self.mlp_extractor(features)
        pi_features, vf_features = features
        return self.mlp_extractor.forward_actor(pi_features), self.mlp_extractor.forward_critic(vf_features)

    def forward(self, obs, deterministic: bool = False, action_masks=None):
        """Rollout step: actions, V(s), log π(a|s)."""
        latent_pi, latent_vf = self._latents(obs)
        distribution = self._distribution(latent_pi, obs, action_masks)
        actions = distribution.get_actions(deterministic=deterministic)
        log_prob = distribution.log_prob(actions)
        return actions.reshape((-1, *self.action_space.shape)), self.value_net(latent_vf), log_prob

    def evaluate_actions(self, obs, actions, action_masks=None):
        """PPO update: V(s), log π(a|s) and entropy for stored actions."""
        latent_pi, latent_vf = self._latents(obs)
        distribution = self._distribution(latent_pi, obs, action_masks)
        return self.value_net(latent_vf), distribution.log_prob(actions), distribution.entropy()

    def get_distribution(self, obs, action_masks=None):
        """π(·|s) for predict(), behaviour cloning and the loader."""
        # the actor's CNN only, as MaskableActorCriticPolicy.get_distribution does (BasePolicy.extract_features)
        features = super(MaskableActorCriticPolicy, self).extract_features(obs, self.pi_features_extractor)
        return self._distribution(self.mlp_extractor.forward_actor(features), obs, action_masks)
