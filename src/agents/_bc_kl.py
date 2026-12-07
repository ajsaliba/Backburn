"""MaskablePPO with a KL penalty towards the behaviour-cloned policy (D226).

Why: in the 30-min learnability run (PHASE5_REPORT §3) PPO drifted away from the cloned nearest rule (entropy and order
changes rising) without getting better. The penalty keeps the new policy close to the clone early on, so PPO improves
on the teacher instead of first forgetting it:

    loss = PPO loss + β(t) · mean over the batch of Σ over the 26 action dims KL(π_θ(·|s) ‖ π_BC(·|s))
    β(t) = β0 · max(0, 1 − decisions done / (fraction × planned decisions))      (β0 0.5, fraction 0.2, 🔴)

π_BC is a frozen copy of the policy right after behaviour cloning (not saved in model.zip). KL(π_θ ‖ π_BC) is the
"reverse" direction used for reference-policy penalties: it is large when the new policy puts weight where the clone
puts almost none. Masked actions have probability 0 in both and add nothing.

`train` is sb3-contrib 2.9's `MaskablePPO.train` with two additions marked "D226": the distribution is built once (the
policy's `_latents` / `_distribution`, exactly what `evaluate_actions` does) so the KL can use it, and the β term.
"""

from __future__ import annotations

import copy

import numpy as np
import torch as th
from sb3_contrib import MaskablePPO
from stable_baselines3.common.utils import explained_variance
from torch.nn import functional as F


def _kl(p, q) -> th.Tensor:
    """KL(p ‖ q) of two categoricals from their (normalised) log-probabilities: Σ_a p(a) · (log p(a) − log q(a)).

    Same value as torch's `kl_divergence` wherever that is finite (D243). Torch returns inf as soon as q's probability
    underflows to exactly 0 in float32 (log q below about −104) while p's does not, although log q is still finite: a
    peaked anchor (U1b, trained with class weights) hit this on the first update and the logged KL was inf. Actions
    with p(a) = 0 (masked) add nothing, as before."""
    return th.where(p.probs > 0, p.probs * (p.logits - q.logits), th.zeros_like(p.probs)).sum(-1)


class _BCAnchoredPPO(MaskablePPO):
    """MaskablePPO + β(t) · KL(π_θ ‖ π_BC); with β0 = 0 or no reference it is plain MaskablePPO."""

    _bc_ref = None  # frozen policy after BC (D226)
    _bc_kl_start = 0.0
    _bc_kl_until = 0  # decisions after which β = 0

    def _excluded_save_params(self) -> list[str]:
        """The frozen reference is a training aid: model.zip stays a plain MaskablePPO model."""
        return [*super()._excluded_save_params(), "_bc_ref", "_bc_kl_start", "_bc_kl_until"]

    def _set_bc_anchor(self, start: float, until_decisions: int, reference=None) -> None:
        """Freeze the current (just behaviour-cloned) policy as π_BC; β falls from `start` to 0 at `until_decisions`.

        Fine-tune mode (D235): `until_decisions` < 0 keeps β constant at `start`, and `reference` (a policy with the
        same network) is the anchor instead of the current policy (e.g. a better clone, or the start model)."""
        self._bc_ref = copy.deepcopy(self.policy if reference is None else reference)
        self._bc_ref.set_training_mode(False)
        for p in self._bc_ref.parameters():
            p.requires_grad_(False)
        self._bc_kl_start, self._bc_kl_until = float(start), int(until_decisions)

    def _bc_kl_coef(self) -> float:
        """β(t), linear from β0 to 0 over the first `until` decisions of the run (constant β0 when `until` < 0)."""
        if self._bc_ref is None or self._bc_kl_until == 0:
            return 0.0
        if self._bc_kl_until < 0:  # D235: fine-tune anchor, constant
            return self._bc_kl_start
        return self._bc_kl_start * max(0.0, 1.0 - self.num_timesteps / self._bc_kl_until)

    def _bc_kl(self, distribution, obs, action_masks) -> th.Tensor:
        """Mean over the batch of Σ_dims KL(π_θ ‖ π_BC)."""
        with th.no_grad():
            ref = self._bc_ref.get_distribution(obs, action_masks=action_masks)
        per_dim = [_kl(p, q) for p, q in zip(distribution.distributions, ref.distributions, strict=True)]
        return th.stack(per_dim, dim=1).sum(dim=1).mean()

    def train(self) -> None:  # noqa: C901 - sb3-contrib's loop, kept in one piece so it can be compared line by line
        """One PPO update on the rollout buffer (sb3-contrib 2.9 MaskablePPO.train + the D226 KL term)."""
        self.policy.set_training_mode(True)
        self._update_learning_rate(self.policy.optimizer)
        clip_range = self.clip_range(self._current_progress_remaining)
        if self.clip_range_vf is not None:
            clip_range_vf = self.clip_range_vf(self._current_progress_remaining)
        beta = self._bc_kl_coef()  # D226
        entropy_losses, pg_losses, value_losses, clip_fractions, bc_kls = [], [], [], [], []
        continue_training = True
        for _epoch in range(self.n_epochs):
            approx_kl_divs = []
            for rollout_data in self.rollout_buffer.get(self.batch_size):
                obs, actions, masks = (
                    rollout_data.observations,
                    rollout_data.actions,
                    rollout_data.action_masks,
                )
                # D226: evaluate_actions, written out so the distribution is available for the KL term
                latent_pi, latent_vf = self.policy._latents(obs)
                distribution = self.policy._distribution(latent_pi, obs, masks)
                values = self.policy.value_net(latent_vf).flatten()
                log_prob, entropy = distribution.log_prob(actions), distribution.entropy()
                advantages = rollout_data.advantages
                if self.normalize_advantage:
                    advantages = (advantages - advantages.mean()) / (advantages.std() + 1e-8)
                ratio = th.exp(log_prob - rollout_data.old_log_prob)
                policy_loss_1 = advantages * ratio
                policy_loss_2 = advantages * th.clamp(ratio, 1 - clip_range, 1 + clip_range)
                policy_loss = -th.min(policy_loss_1, policy_loss_2).mean()
                pg_losses.append(policy_loss.item())
                clip_fractions.append(th.mean((th.abs(ratio - 1) > clip_range).float()).item())
                if self.clip_range_vf is None:
                    values_pred = values
                else:
                    values_pred = rollout_data.old_values + th.clamp(
                        values - rollout_data.old_values, -clip_range_vf, clip_range_vf
                    )
                value_loss = F.mse_loss(rollout_data.returns, values_pred)
                value_losses.append(value_loss.item())
                entropy_loss = -th.mean(entropy)
                entropy_losses.append(entropy_loss.item())
                loss = policy_loss + self.ent_coef * entropy_loss + self.vf_coef * value_loss
                if beta > 0.0:  # D226
                    bc_kl = self._bc_kl(distribution, obs, masks)
                    bc_kls.append(bc_kl.item())
                    loss = loss + beta * bc_kl
                with th.no_grad():
                    log_ratio = log_prob - rollout_data.old_log_prob
                    approx_kl_div = th.mean((th.exp(log_ratio) - 1) - log_ratio).cpu().numpy()
                    approx_kl_divs.append(approx_kl_div)
                if self.target_kl is not None and approx_kl_div > 1.5 * self.target_kl:
                    continue_training = False
                    break
                self.policy.optimizer.zero_grad()
                loss.backward()
                th.nn.utils.clip_grad_norm_(self.policy.parameters(), self.max_grad_norm)
                self.policy.optimizer.step()
            self._n_updates += 1
            if not continue_training:
                break
        explained_var = explained_variance(
            self.rollout_buffer.values.flatten(), self.rollout_buffer.returns.flatten()
        )
        self.logger.record("train/entropy_loss", np.mean(entropy_losses))
        self.logger.record("train/policy_gradient_loss", np.mean(pg_losses))
        self.logger.record("train/value_loss", np.mean(value_losses))
        self.logger.record("train/approx_kl", np.mean(approx_kl_divs))
        self.logger.record("train/clip_fraction", np.mean(clip_fractions))
        self.logger.record("train/loss", loss.item())
        self.logger.record("train/explained_variance", explained_var)
        self.logger.record("train/n_updates", self._n_updates, exclude="tensorboard")
        self.logger.record("train/clip_range", clip_range)
        self.logger.record("train/bc_kl_coef", beta)  # D226
        self.logger.record("train/bc_kl", float(np.mean(bc_kls)) if bc_kls else 0.0)  # D226
        if self.clip_range_vf is not None:
            self.logger.record("train/clip_range_vf", clip_range_vf)
