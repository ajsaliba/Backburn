"""Unit-centric actor (long run 2026-12-06, proposed): each unit chooses its sector from what is around IT.

Why: SectorCNN + one dense layer fitted on nearest's orders gets a unit's sector right only 55 % of the time without
the keep bonus (PHASE2_2026-12-05_hidden_bug_checks.md §1.4). "The burning sector nearest to THIS unit" is a per-unit
spatial arg-min, and the old actor has to learn it separately for every (slot, sector) pair through one 875-wide
layer. This actor computes the same thing once and shares it across slots and sectors:

    grid [14, N, N] + 2 coordinate channels (CoordConv) ─ conv 3×3 ─ ReLU ─ conv 3×3 ─ ReLU → trunk [C, N, N]
    trunk ─ conv k=s=N/8 → sector features [S, 8, 8]                (one cell per action sector, as in SectorCNN)
    trunk ─ crop centred on each unit (bilinear, `crop_span` of the window) ─ 2 strided convs → crop vector per unit
    unit vector u = MLP(crop vector, the unit's own vec block, slot one-hot, global vec, mean sector features)
    sector logit(unit, s) = MLP(sector features[s], u, dx, dy, distance from the unit to s, "s is my current sector")
    mode logits(unit)     = MLP(u)  (the first n_modes of 4, per the slot's type)

The observation, the action and the mask are unchanged (contract v3): the crops, coordinates and distances are
computed inside the forward pass from the grid and the unit's x / y in `vec` (fractions of the window side; x = column,
y = row, sector id row-major, `src/contract.py` sector_of_cell). The CRITIC is R1's, unchanged: this policy subclasses
`_KeepOrderPolicy` and builds every network R1 has (SectorCNN critic + MLP + value head), so R1's weights load into it
exactly. R1's actor parts (pi CNN, policy MLP, action_net, keep weights) stay in the file but are not used.
"""

from __future__ import annotations

import gymnasium as gym
import torch
from torch import nn
from torch.nn import functional as F

from src.agents.network import _KeepOrderPolicy, _slot_field_indices
from src.contract import N_SLOTS, SECTORS_PER_SIDE, VEC_GLOBAL_FIELDS, VEC_UNIT_FIELDS

_N_SECTORS = SECTORS_PER_SIDE * SECTORS_PER_SIDE
_MAX_MODES = 4
_HEAD_DEFAULTS = {  # 🔴 sizes chosen for this experiment (not tuned); saved in model.zip with the policy
    "trunk_channels": 32,
    "sector_channels": 64,
    "crop_cells": 24,  # crop resolution (pooled cells sampled per side)
    "crop_span": 0.5,  # crop side as a fraction of the window side (0.5 of W 192 × 30 m = 2.9 km)
    "unit_features": 128,
    "scorer_hidden": 128,
}


class _UnitHead(nn.Module):
    """obs → the 875 action logits (13 slots × (64 sector + n_modes)); masked by the caller."""

    def __init__(self, observation_space: gym.spaces.Dict, nvec: list[int], **sizes):
        super().__init__()
        s = {**_HEAD_DEFAULTS, **sizes}
        n_ch, side, _ = observation_space["grid"].shape
        self.side, self.crop_cells, self.crop_span = side, int(s["crop_cells"]), float(s["crop_span"])
        self.n_modes = [int(n) for n in nvec[1::2]]
        c, sc, uf, hid = (
            int(s["trunk_channels"]),
            int(s["sector_channels"]),
            int(s["unit_features"]),
            int(s["scorer_hidden"]),
        )
        self.trunk = nn.Sequential(
            nn.Conv2d(n_ch + 2, c, 3, padding=1), nn.ReLU(), nn.Conv2d(c, c, 3, padding=1), nn.ReLU()
        )
        cell = side // SECTORS_PER_SIDE
        self.sector_net = nn.Sequential(nn.Conv2d(c, sc, kernel_size=cell, stride=cell), nn.ReLU())
        self.crop_net = nn.Sequential(
            nn.Conv2d(c, c, 3, stride=2, padding=1), nn.ReLU(),
            nn.Conv2d(c, c, 3, stride=2, padding=1), nn.ReLU(), nn.Flatten(),
        )  # fmt: skip
        crop_out = c * ((self.crop_cells + 3) // 4) ** 2
        self.crop_fc = nn.Sequential(nn.Linear(crop_out, uf), nn.ReLU())
        n_glob, n_unit = len(VEC_GLOBAL_FIELDS), len(VEC_UNIT_FIELDS)
        self.unit_net = nn.Sequential(
            nn.Linear(uf + n_unit + N_SLOTS + n_glob + sc, uf), nn.ReLU(), nn.Linear(uf, uf), nn.ReLU()
        )
        self.score_s = nn.Linear(
            sc, hid
        )  # the three parts of the scorer's first layer, added (= one Linear on concat)
        self.score_u = nn.Linear(uf, hid, bias=False)
        self.score_r = nn.Linear(4, hid, bias=False)
        self.score_out = nn.Sequential(nn.ReLU(), nn.Linear(hid, hid), nn.ReLU(), nn.Linear(hid, 1))
        self.mode_net = nn.Sequential(nn.Linear(uf, hid), nn.ReLU(), nn.Linear(hid, _MAX_MODES))
        # fixed (no weights): coordinate channels, sector centres, slot one-hots, vec positions
        lin = (torch.arange(side, dtype=torch.float32) + 0.5) / side * 2 - 1
        yy, xx = torch.meshgrid(lin, lin, indexing="ij")
        self.register_buffer("_coords", torch.stack([xx, yy]).unsqueeze(0), persistent=False)
        centre = (torch.arange(SECTORS_PER_SIDE, dtype=torch.float32) + 0.5) / SECTORS_PER_SIDE
        cy, cx = torch.meshgrid(centre, centre, indexing="ij")  # row-major sector ids, as the contract
        self.register_buffer("_sector_xy", torch.stack([cx.flatten(), cy.flatten()], -1), persistent=False)
        self.register_buffer("_slot_onehot", torch.eye(N_SLOTS), persistent=False)
        start = len(VEC_GLOBAL_FIELDS)
        self.register_buffer("_unit_cols", torch.arange(start, start + N_SLOTS * n_unit).view(N_SLOTS, n_unit),
                             persistent=False)  # fmt: skip
        self.register_buffer("_x", torch.tensor(_slot_field_indices("x")), persistent=False)
        self.register_buffer("_y", torch.tensor(_slot_field_indices("y")), persistent=False)
        self.register_buffer("_sector", torch.tensor(_slot_field_indices("sector")), persistent=False)
        status = [_slot_field_indices(f) for f in VEC_UNIT_FIELDS if f.startswith("status_")]
        self.register_buffer("_status", torch.tensor(status), persistent=False)  # [n_status, N_SLOTS]

    def _crops(self, trunk: torch.Tensor, xy: torch.Tensor) -> torch.Tensor:
        """[B·13, C, k, k]: the trunk around every unit, sampled on a k×k lattice centred on it (zeros off the map)."""
        b, k = trunk.shape[0], self.crop_cells
        offs = (
            torch.arange(k, device=trunk.device, dtype=trunk.dtype) + 0.5
        ) / k * 2 - 1  # −1…1 across the crop
        oy, ox = torch.meshgrid(offs, offs, indexing="ij")
        centre = xy * 2 - 1  # window fractions → grid_sample's −1…1
        gx = centre[:, :, 0, None, None] + ox * self.crop_span  # [B, 13, k, k]
        gy = centre[:, :, 1, None, None] + oy * self.crop_span
        grid = torch.stack([gx, gy], -1).reshape(b, N_SLOTS * k, k, 2)  # 13 crops stacked along the rows
        out = F.grid_sample(trunk, grid, mode="bilinear", padding_mode="zeros", align_corners=False)
        return out.view(b, trunk.shape[1], N_SLOTS, k, k).transpose(1, 2).reshape(b * N_SLOTS, -1, k, k)

    def forward(self, obs: dict[str, torch.Tensor]) -> torch.Tensor:
        grid, vec = obs["grid"].float(), obs["vec"].float()
        b = grid.shape[0]
        trunk = self.trunk(torch.cat([grid, self._coords.expand(b, -1, -1, -1)], 1))
        sectors = self.sector_net(trunk).flatten(2).transpose(1, 2)  # [B, 64, S]
        xy = torch.stack([vec[:, self._x], vec[:, self._y]], -1)  # [B, 13, 2]
        crop = self.crop_fc(self.crop_net(self._crops(trunk, xy))).view(b, N_SLOTS, -1)
        own = vec[:, self._unit_cols]  # [B, 13, 15] each slot's own status block
        glob = vec[:, : len(VEC_GLOBAL_FIELDS)]
        ctx = torch.cat([glob, sectors.mean(1)], -1).unsqueeze(1).expand(-1, N_SLOTS, -1)
        u = self.unit_net(torch.cat([crop, own, self._slot_onehot.expand(b, -1, -1), ctx], -1))  # [B, 13, U]
        rel = self._sector_xy.view(1, 1, _N_SECTORS, 2) - xy.unsqueeze(2)  # [B, 13, 64, 2]
        current = (vec[:, self._sector] * (_N_SECTORS - 1)).round().long().clamp(0, _N_SECTORS - 1)
        present = vec[:, self._status].sum(1).clamp(0, 1)  # [B, 13]
        is_current = F.one_hot(current, _N_SECTORS).float() * present.unsqueeze(-1)
        rel4 = torch.cat([rel, rel.norm(dim=-1, keepdim=True), is_current.unsqueeze(-1)], -1)
        h = self.score_s(sectors).unsqueeze(1) + self.score_u(u).unsqueeze(2) + self.score_r(rel4)
        sector_logits = self.score_out(h).squeeze(-1)  # [B, 13, 64]
        mode_logits = self.mode_net(u)  # [B, 13, 4]
        parts = []
        for slot, n in enumerate(self.n_modes):
            parts += [sector_logits[:, slot], mode_logits[:, slot, :n]]
        return torch.cat(parts, 1)


class _UnitPolicy(_KeepOrderPolicy):
    """R1's policy with the actor replaced by `_UnitHead`; the critic path (vf CNN → MLP → value) is R1's."""

    def __init__(self, *args, unit_head: dict | None = None, **kwargs):
        self._unit_head_sizes = dict(unit_head or {})
        super().__init__(*args, **kwargs)

    def _get_constructor_parameters(self) -> dict:
        return {**super()._get_constructor_parameters(), "unit_head": self._unit_head_sizes}

    def _build(self, lr_schedule) -> None:
        """The head exists before SB3 builds the optimizer, so PPO trains it."""
        self._unit_head = _UnitHead(self.observation_space, [int(n) for n in self.action_space.nvec],
                                    **self._unit_head_sizes)  # fmt: skip
        super()._build(lr_schedule)

    def _distribution(self, latent_pi, obs, action_masks):
        """Logits from the unit head (the latent of R1's actor MLP is not used), then the env's mask."""
        distribution = self.action_dist.proba_distribution(action_logits=self._unit_head(obs))
        if action_masks is not None:
            distribution.apply_masking(action_masks)
        return distribution

    def forward(self, obs, deterministic: bool = False, action_masks=None):
        distribution = self._distribution(None, obs, action_masks)
        actions = distribution.get_actions(deterministic=deterministic)
        log_prob = distribution.log_prob(actions)
        return actions.reshape((-1, *self.action_space.shape)), self.predict_values(obs), log_prob

    def evaluate_actions(self, obs, actions, action_masks=None):
        distribution = self._distribution(None, obs, action_masks)
        return self.predict_values(obs), distribution.log_prob(actions), distribution.entropy()

    def get_distribution(self, obs, action_masks=None):
        return self._distribution(None, obs, action_masks)
