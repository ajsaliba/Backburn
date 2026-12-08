"""Brain trace (D241): record WHY the trained commander gives each order, for the viewer's Brain mode.

    uv run python scripts/train_commander.py --explain experiments/<run>/model --tile chouf_01 --seed 13 --hour 9

The same scenario is first recorded as a normal episode by CHRONICLE (`scripts/make_sample_episode.py --policy
ppo:<model> ...`); this module plays it again with the same model, seed and reset options (the simulator is
deterministic and the model plays its arg-max), and at every decision it opens the network up and writes down:

    what it saw      the 14 input channels of the observation (96 × 96, as the network gets them)
    what it computed the activations of every layer: 3×3 conv (strongest 8 of its channels), the sector conv
                     (64 channels × 8 × 8, one cell per action sector), the dense layers, the actor and critic heads
    what it chose    per unit: the probability of each of the 64 sectors and of each mode AFTER the env's mask, the
                     chosen order, its confidence, the "keep the current sector" bonus (D209), and what the teacher
                     rule (`nearest`, the behaviour-cloning teacher) would have ordered in the same state
    why              per unit: a saliency map (|∂ log π(order) / ∂ input|, where a change of the input would change
                     the order most) and the evidence shares: |gradient × (input − its map mean)| per grid channel
                     (the channel's spatial pattern; a constant channel scores 0) and |gradient × input| per group
                     of the status vector, i.e. which inputs the order actually leaned on
    how it is judged the critic's V(s), the reward received, the TD error δ = r + γ V(s') − V(s), the GAE advantage
                     and the return-to-go: exactly the numbers PPO's update uses to make an order more or less likely

plus the run's training story (behaviour-cloning epochs, PPO updates, curriculum stages, validation evaluations next
to the baselines) read from the run folder, so the viewer can show how the network came to behave like this.

Nothing here trains or changes the model; it runs on the CPU. Gradients are taken only to explain (saliency).
Output: web/public/data/brain/<episode run id>.json.gz + brain/index.json (the viewer's list of explained runs).
The episode run id is `<tile>_ppo_s<seed>`, the id `make_sample_episode.py` gives the same scenario.
"""

from __future__ import annotations

import base64
import gzip
import json
import time
from pathlib import Path

import numpy as np

from src.contract import (
    CONTRACT_VERSION,
    GAMMA,
    N_SLOTS,
    SECTORS_PER_SIDE,
    VEC_GLOBAL_FIELDS,
    VEC_UNIT_FIELDS,
    Channel,
)
from src.env.wildfire_env import WildfireEnv
from src.policies import get_policy

_ROOT = Path(__file__).resolve().parents[2]
_OUT = _ROOT / "web" / "public" / "data" / "brain"
_TRACE_FORMAT = 1  # bump when the file's shape changes (web/src/lib/brain.ts reads it)
_N_SECTORS = SECTORS_PER_SIDE * SECTORS_PER_SIDE
_CONV1_KEEP = (
    8  # strongest channels of the first convolution kept per decision (all 32 would triple the file)
)
_TYPE_NAMES = ["heli", "engine", "handcrew", "drone"]  # contract UNIT_TYPE_NAMES (episode-file names)
# Status-vector groups for the evidence shares (field names from the contract layout).
_VEC_GROUPS = {
    "time & daylight": ["time_sin", "time_cos", "night", "min_to_dark"],
    "wind now": ["wind_speed", "wind_dir_sin", "wind_dir_cos"],
    "wind forecast": ["forecast_wind_speed", "forecast_dir_sin", "forecast_dir_cos"],
    "fuel moisture": ["moisture_very_dry", "moisture_dry", "moisture_moderate"],
}


# ---------------------------------------------------------------- small helpers


def _b64(a: np.ndarray) -> str:
    """uint8 array → base64 text (the viewer decodes it with atob)."""
    return base64.b64encode(np.ascontiguousarray(a, dtype=np.uint8).tobytes()).decode("ascii")


def _q8(a: np.ndarray, lo: float | None = None, hi: float | None = None) -> list:
    """[lo, hi, base64 of uint8]: `a` scaled linearly from [lo, hi] to 0-255 (lossy, for drawing only)."""
    a = np.asarray(a, dtype=np.float32)
    lo = float(a.min()) if lo is None else lo
    hi = float(a.max()) if hi is None else hi
    span = hi - lo if hi > lo else 1.0
    return [round(lo, 5), round(hi, 5), _b64(np.clip(np.rint((a - lo) / span * 255.0), 0, 255))]


def _pool2(a: np.ndarray) -> np.ndarray:
    """[..., N, N] → [..., N/2, N/2] by 2 × 2 means (thumbnails)."""
    *lead, n, _ = a.shape
    return a.reshape(*lead, n // 2, 2, n // 2, 2).mean(axis=(-3, -1))


def _r(x: float, nd: int = 4) -> float:
    return round(float(x), nd)


# ---------------------------------------------------------------- the network, opened up


class _Brain:
    """A loaded MaskablePPO commander with every layer reachable (the same modules `src.agents.network` builds).

    Two kinds of actor are opened up (the critic is the same SectorCNN critic in both):
      "sector"  SectorCNN + dense layers + keep bonus (`_KeepOrderPolicy`: the 72 h lab PPO, R1, R2).
                `forward` repeats, step by step, what it does in `get_distribution` and `predict`.
      "unit"    the unit-centric head (`src/agents/_unitnet.py` `_UnitPolicy`: U1b, long run B). `_forward_unit` runs
                the head's OWN forward pass and catches its layers with forward hooks, so nothing is re-implemented.
    `check` proves on every decision that the arg-max of these logits is the model's own `predict` (so the trace
    explains the order that was actually given, not a look-alike)."""

    def __init__(self, model_path: Path):
        import torch
        from sb3_contrib import MaskablePPO

        self.torch = torch
        from src.agents.loader import _LIGHT  # same component: the inference-only load (no 1.3 GB buffer)

        self.model = MaskablePPO.load(str(model_path), device="cpu", custom_objects=_LIGHT)
        self.pol = self.model.policy.eval()
        self.nvec = [int(n) for n in self.pol.action_space.nvec]
        self.starts = np.cumsum([0, *self.nvec])  # first logit of each action dim
        shared = self.pol.share_features_extractor
        self.actor_cnn = self.pol.features_extractor if shared else self.pol.pi_features_extractor
        self.critic_cnn = self.pol.features_extractor if shared else self.pol.vf_features_extractor
        # A unit-centric policy keeps R1's actor parts in the file but never uses them (its logits come from the head).
        self.unit_head = getattr(self.pol, "_unit_head", None)
        self.kind = "unit" if self.unit_head is not None else "sector"
        keep = getattr(self.pol, "_keep_weight", None)
        used = keep is not None and self.kind == "sector"  # the unit head adds no keep bonus
        self.keep_weight = keep.detach().numpy().astype(float) if used else np.zeros(N_SLOTS)

    def _tensors(self, obs: dict):
        t = self.torch
        grid = t.as_tensor(obs["grid"], dtype=t.float32).unsqueeze(0)
        vec = t.as_tensor(obs["vec"], dtype=t.float32).unsqueeze(0)
        return grid, vec

    def forward(self, grid, vec, mask):
        """Actor pass with intermediates. grid [B,14,N,N], vec [B,V], mask [875] bool → dict of tensors."""
        if self.kind == "unit":
            return self._forward_unit(grid, vec, mask)
        t, cnn = self.torch, self.actor_cnn
        conv1 = cnn.grid_net[1](cnn.grid_net[0](grid))  # 3×3 conv + ReLU: local fire-front shape  [B,32,N,N]
        sector = cnn.grid_net[3](cnn.grid_net[2](conv1))  # kernel = stride = one sector + ReLU     [B,64,8,8]
        order = cnn._order_map(
            vec
        )  # where each unit is ordered now (fixed, no weights)            [B,13,8,8]
        grid_feat = cnn._sector_net(t.cat([sector, order], dim=1))  # dense over all 64 sectors     [B,256]
        vec_feat = cnn.vec_net(vec)  # time, wind, unit status                                      [B,64]
        latent = self.pol.mlp_extractor.forward_actor(
            t.cat([grid_feat, vec_feat], dim=1)
        )  # actor MLP [B,256]
        raw = self.pol.action_net(latent)  # 875 logits = 26 categoricals (sector, mode) × 13 units
        bonus = self.pol._keep_bonus({"vec": vec}) if hasattr(self.pol, "_keep_bonus") else t.zeros_like(raw)
        logits = (raw + bonus).masked_fill(~t.as_tensor(mask, dtype=t.bool), -1e8)  # the env's mask
        logp = t.cat(
            [
                t.log_softmax(logits[:, a:b], dim=1)
                for a, b in zip(self.starts[:-1], self.starts[1:], strict=True)
            ],
            dim=1,
        )
        return {"conv1": conv1, "sector": sector, "grid_feat": grid_feat, "vec_feat": vec_feat,
                "latent": latent, "raw": raw, "bonus": bonus, "logp": logp}  # fmt: skip

    def _log_softmax_dims(self, logits):
        """log π per action dim (26 categoricals) from the 875 masked logits."""
        t = self.torch
        pairs = zip(self.starts[:-1], self.starts[1:], strict=True)
        return t.cat([t.log_softmax(logits[:, a:b], dim=1) for a, b in pairs], dim=1)

    def _forward_unit(self, grid, vec, mask):
        """Unit-centric actor with intermediates: the head's own forward, its layers caught by forward hooks.

        The per-unit layers (crop features, unit vector, scorer hidden layer) are [B, 13, F]; the viewer's dense panels
        show one vector, so they are averaged over the PRESENT units (absent slots are zeros and would dilute it). The
        scorer's hidden layer is taken at each unit's chosen sector (the one its order points at)."""
        from src.agents.network import _current_orders  # same component (COMMANDER)

        t, head = self.torch, self.unit_head
        caught: dict = {}
        layers = {"conv1": head.trunk[1], "sector": head.sector_net, "crop": head.crop_fc, "unit": head.unit_net,
                  "score": head.score_out[2]}  # fmt: skip
        hooks = [m.register_forward_hook(lambda _m, _i, out, k=k: caught.__setitem__(k, out)) for k, m in layers.items()]
        try:
            raw = head({"grid": grid, "vec": vec})  # exactly what _UnitPolicy._distribution uses
        finally:
            for h in hooks:
                h.remove()
        logp = self._log_softmax_dims(raw.masked_fill(~t.as_tensor(mask, dtype=t.bool), -1e8))
        b = grid.shape[0]
        _, present = _current_orders(vec)  # [B,13] 0/1
        weight = (present / present.sum(dim=1, keepdim=True).clamp(min=1.0)).unsqueeze(-1)

        def over_units(x):  # [B,13,F] → [B,F], mean over present units
            return (x * weight).sum(dim=1)

        chosen = t.stack([logp[:, a:b_].argmax(dim=1) for a, b_ in zip(self.starts[0:-1:2], self.starts[1::2], strict=True)], 1)
        score = caught["score"]  # [B,13,64,hidden]
        at_chosen = score.gather(2, chosen[:, :, None, None].expand(-1, -1, 1, score.shape[-1])).squeeze(2)
        return {"conv1": caught["conv1"], "sector": caught["sector"],
                "grid_feat": over_units(caught["crop"].view(b, N_SLOTS, -1)), "vec_feat": over_units(caught["unit"]),
                "latent": over_units(at_chosen), "raw": raw, "bonus": t.zeros_like(raw), "logp": logp}  # fmt: skip

    def held_sectors(self, vec) -> list[int | None]:
        """The sector each slot holds now, decoded from `vec` (None for an absent slot); the unit head's input
        "is this my current sector" points there."""
        from src.agents.network import _current_orders

        sector, present = _current_orders(vec)
        return [int(s) if p > 0 else None for s, p in zip(sector[0].tolist(), present[0].tolist(), strict=True)]

    def value(self, grid, vec):
        """Critic pass: (latent [B,256], V(s) [B]) in the learner's (scaled) reward units."""
        cnn = self.critic_cnn
        feat = cnn({"grid": grid, "vec": vec})
        latent = self.pol.mlp_extractor.forward_critic(feat)
        return latent, self.pol.value_net(latent).squeeze(-1)

    def chosen(self, logp: np.ndarray) -> np.ndarray:
        """Arg-max of every action dim (what `predict(deterministic=True)` returns)."""
        return np.array(
            [int(np.argmax(logp[a:b])) for a, b in zip(self.starts[:-1], self.starts[1:], strict=True)]
        )

    def check(self, obs: dict, mask: np.ndarray, action: np.ndarray) -> None:
        """The traced order must be the model's own order (else the explanation would explain something else)."""
        own, _ = self.model.predict(obs, action_masks=mask, deterministic=True)
        if not np.array_equal(np.asarray(own, dtype=np.int64), action):
            raise RuntimeError(
                f"traced action {action.tolist()} differs from model.predict {np.asarray(own).tolist()}"
            )

    def saliency(self, obs: dict, mask: np.ndarray, action: np.ndarray, slots: list[int]):
        """Per present slot: |∂ log π(sector, mode) / ∂ grid| summed over channels [S,N,N], and |gradient × input|
        per grid channel against its map mean [S,14] and per vec field [S,V]. One backward pass for all slots (one batch row per slot)."""
        t = self.torch
        grid, vec = self._tensors(obs)
        n = len(slots)
        grid_b = grid.repeat(n, 1, 1, 1).requires_grad_(True)
        vec_b = vec.repeat(n, 1).requires_grad_(True)
        logp = self.forward(grid_b, vec_b, mask)["logp"]
        rows = t.arange(n)
        picked = t.tensor([self.starts[2 * s] + action[2 * s] for s in slots])
        picked_mode = t.tensor([self.starts[2 * s + 1] + action[2 * s + 1] for s in slots])
        (logp[rows, picked] + logp[rows, picked_mode]).sum().backward()
        g_grid, g_vec = grid_b.grad.numpy(), vec_b.grad.numpy()
        where = np.abs(g_grid).sum(axis=1)  # [S,N,N]
        # Against each channel's map mean: a constant channel (all-ones `seen`, the offset of elevation) carries no
        # "where" and acts like a bias; plain gradient × input would credit it heavily for nothing (D241).
        x = grid.numpy()
        by_channel = np.abs(g_grid * (x - x.mean(axis=(2, 3), keepdims=True))).sum(axis=(2, 3))  # [S,14]
        by_field = np.abs(g_vec * vec.numpy())  # [S,V]
        return where, by_channel, by_field


# ---------------------------------------------------------------- one decision, written down


def _evidence(by_channel: np.ndarray, by_field: np.ndarray, slot: int) -> dict[str, float]:
    """Shares (sum 1) of what one order leaned on: each grid channel, the vec groups, its own state, other units."""
    names = {c.value: c.name.lower() for c in Channel}
    parts = {names[i]: float(v) for i, v in enumerate(by_channel)}
    n_global, width = len(VEC_GLOBAL_FIELDS), len(VEC_UNIT_FIELDS)
    for group, fields in _VEC_GROUPS.items():
        parts[group] = float(sum(by_field[VEC_GLOBAL_FIELDS.index(f)] for f in fields))
    units = by_field[n_global:].reshape(N_SLOTS, width).sum(axis=1)
    parts["own status"] = float(units[slot])
    parts["other units"] = float(units.sum() - units[slot])
    total = sum(parts.values()) or 1.0
    return {k: _r(v / total) for k, v in sorted(parts.items(), key=lambda kv: -kv[1])}


def _decision(brain: _Brain, env: WildfireEnv, obs: dict, teacher, rng, static: set[int]) -> dict:
    """Everything the viewer shows for one decision, before the env steps."""
    t = brain.torch
    mask = env.action_masks()
    with t.no_grad():
        grid, vec = brain._tensors(obs)
        out = brain.forward(grid, vec, mask)
        latent_vf, value = brain.value(grid, vec)
    logp = out["logp"][0].numpy()
    action = brain.chosen(logp)
    brain.check(obs, mask, action)
    present = [s for s, u in enumerate(env.slot_units) if u is not None]
    where, by_channel, by_field = brain.saliency(obs, mask, action, present)
    rule = np.asarray(teacher(obs, mask, env.fleet, rng), dtype=np.int64)

    held_now = brain.held_sectors(vec)
    conv1 = out["conv1"][0].numpy()
    strongest = np.argsort(-conv1.mean(axis=(1, 2)))[:_CONV1_KEEP]
    units = []
    for i, slot in enumerate(present):
        unit = env.slot_units[slot]
        a, b = brain.starts[2 * slot], brain.starts[2 * slot + 1]
        p_sector = np.exp(logp[a:b])
        p_mode = np.exp(logp[b : brain.starts[2 * slot + 2]])
        sec, mode = int(action[2 * slot]), int(action[2 * slot + 1])
        if brain.kind == "unit":
            held = held_now[slot]
        else:
            held = int(np.argmax(out["bonus"][0, a:b].numpy())) if out["bonus"][0, a:b].abs().sum() > 0 else None
        top = np.argsort(-p_sector)[:5]
        sal = _pool2(where[i])
        units.append({
            "slot": slot,
            "id": unit.uid,
            "type": _TYPE_NAMES[int(unit.unit_type)],
            "sector": sec,
            "mode": mode,
            "p_sector": _r(p_sector[sec]),
            "p_mode": _r(p_mode[mode]),
            "sector_probs": [_r(p, 4) for p in p_sector],
            "mode_probs": [_r(p, 4) for p in p_mode],
            "top": [[int(s), _r(p_sector[s])] for s in top],
            "allowed_sectors": int(mask[a:b].sum()),
            "allowed_modes": [bool(m) for m in mask[b : brain.starts[2 * slot + 2]]],
            "entropy": _r(-(p_sector[p_sector > 0] * np.log(p_sector[p_sector > 0])).sum()),
            "held_sector": held,  # the sector it holds now (the keep bonus goes there), None before its first order
            "keep_bonus": _r(brain.keep_weight[slot], 3),
            "raw_logit_chosen": _r(out["raw"][0, a + sec]),
            "teacher": [int(rule[2 * slot]), int(rule[2 * slot + 1])],
            "saliency": _q8(sal, 0.0, float(sal.max()) or 1.0),
            "evidence": _evidence(by_channel[i], by_field[i], slot),
        })  # fmt: skip

    def dense(x) -> list:
        return _q8(x[0].numpy(), 0.0)

    grid_np = obs["grid"]
    return {
        "t": int(env.t),
        "value_scaled": _r(value.item(), 5),
        "action": action.tolist(),
        "grid": {str(c): _q8(grid_np[c]) for c in range(grid_np.shape[0]) if c not in static},
        "conv1": {
            "channels": strongest.tolist(),
            "maps": [_q8(_pool2(conv1[c]), 0.0) for c in strongest],
            "mean": _q8(_pool2(conv1.mean(axis=0)), 0.0),
            "channel_means": [_r(v, 3) for v in conv1.mean(axis=(1, 2))],
        },  # fmt: skip
        "sector": _q8(out["sector"][0].numpy(), 0.0),  # [64 ch, 8, 8]
        "dense": {
            "grid_feat": dense(out["grid_feat"]),
            "vec_feat": dense(out["vec_feat"]),
            "actor": dense(out["latent"]),
            "critic": dense(latent_vf),
        },  # fmt: skip
        "units": units,
    }


# ---------------------------------------------------------------- the run's training story


def _read_jsonl(path: Path) -> list[dict]:
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def _read_json(path: Path) -> dict | list | None:
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


def _training_story(run_dir: Path) -> dict:
    """How this model was trained, from its run folder (any missing file is simply left out)."""
    import yaml

    cfg = (
        yaml.safe_load((run_dir / "config.yaml").read_text(encoding="utf-8"))
        if (run_dir / "config.yaml").exists()
        else {}
    )
    tcfg = cfg.get("training", cfg) if isinstance(cfg, dict) else {}
    log = _read_jsonl(run_dir / "logs" / "train.jsonl")
    keep = ("step", "train_learning_rate", "train_entropy_loss", "train_policy_gradient_loss", "train_value_loss",
            "train_clip_fraction", "train_approx_kl", "train_explained_variance", "rollout_ep_rew_mean")  # fmt: skip
    updates = [
        {k: e[k] for k in keep if k in e} | {"stage": e.get("stage")}
        for e in log
        if e.get("event") == "ppo_update"
    ]
    rollouts = [{"decisions": e.get("decisions"), "decisions_per_s": e.get("decisions_per_s"), "stage": e.get("stage"),
                 "elapsed_h": e.get("elapsed_h")} for e in log if e.get("event") == "rollout"]  # fmt: skip
    return {
        "run": run_dir.name,
        "smoke": "smoke" in run_dir.name,
        "commit": (run_dir / "commit.txt").read_text(encoding="utf-8").strip() if (run_dir / "commit.txt").exists() else None,
        "settings": {k: tcfg.get(k) for k in ("ppo", "bc", "network", "curriculum", "budget") if k in tcfg},
        "bc": _read_json(run_dir / "bc.json"),
        "stages": _read_json(run_dir / "stages.json"),
        "evals": _read_jsonl(run_dir / "eval.jsonl"),
        "updates": updates,
        "rollouts": rollouts,
        "checks": _read_json(run_dir / "training_check.json"),
        "reward_scale": _read_json(run_dir / "reward_scale.json"),
        "model_meta": _read_json(run_dir / "model_meta.json"),
    }  # fmt: skip


def _reward_scale(run_dir: Path, story: dict, hops: int = 3) -> float:
    """The factor the critic's V(s) is scaled by (V / scale = env reward units).

    A PPO run writes reward_scale.json; a fine-tune records it in finetune.json; a model derived from another one
    (U1b: config.yaml `start_model` = R1, whose critic it kept exactly) uses its start model's scale. 1.0 if none."""
    import yaml

    found = (story.get("reward_scale") or {}).get("reward_scale")
    if found is None and (run_dir / "finetune.json").exists():
        found = json.loads((run_dir / "finetune.json").read_text(encoding="utf-8")).get("reward_scale")
    if found is not None:
        return float(found)
    cfg_path = run_dir / "config.yaml"
    if hops > 0 and cfg_path.exists():
        cfg = yaml.safe_load(cfg_path.read_text(encoding="utf-8")) or {}
        starts = [v.get("start_model") for v in cfg.values() if isinstance(v, dict) and v.get("start_model")]
        if starts:
            start_dir = (_ROOT / str(starts[0]).replace("\\", "/")).parent
            if start_dir.exists() and start_dir != run_dir:
                return _reward_scale(start_dir, {"reward_scale": _read_json(start_dir / "reward_scale.json")}, hops - 1)
    return 1.0


def _architecture(brain: _Brain, grid_shape: tuple, vec_size: int) -> list[dict]:
    """The layers in order with their output shape and number of weights (the viewer draws this as the network)."""
    if brain.kind == "unit":
        return _architecture_unit(brain, grid_shape, vec_size)
    cnn, pol = brain.actor_cnn, brain.pol
    count = lambda m: int(sum(p.numel() for p in m.parameters()))  # noqa: E731
    c, n, _ = grid_shape
    conv1, conv2 = cnn.grid_net[0], cnn.grid_net[2]
    actor_layers = [m for m in pol.mlp_extractor.policy_net if hasattr(m, "out_features")]
    critic_layers = [m for m in pol.mlp_extractor.value_net if hasattr(m, "out_features")]
    return [
        {"id": "grid", "name": "Map input", "shape": [c, n, n], "params": 0,
         "what": "14 channels the simulator gives: fire, water, lines, terrain, value, threat, units, what the drones saw"},
        {"id": "vec", "name": "Status input", "shape": [vec_size], "params": 0,
         "what": "time, wind now and forecast, fuel moisture, and every unit's position, status, water, fuel and order"},
        {"id": "conv1", "name": "Conv 3×3", "shape": [conv1.out_channels, n, n], "params": count(conv1),
         "what": "local patterns at full detail: the fire front's edge, wet cells, steep slopes next to fire"},
        {"id": "sector", "name": "Sector conv", "shape": [conv2.out_channels, SECTORS_PER_SIDE, SECTORS_PER_SIDE],
         "params": count(conv2), "what": f"kernel = stride = one sector ({conv2.kernel_size[0]} pooled cells): cell i "
         "describes exactly the sector i an order points at"},
        {"id": "order", "name": "Order map", "shape": [N_SLOTS, SECTORS_PER_SIDE, SECTORS_PER_SIDE], "params": 0,
         "what": "a 1 where each unit is ordered now (no weights: decoded from the status input, D209)"},
        {"id": "grid_feat", "name": "Dense (map)", "shape": [cnn._sector_net[1].out_features],
         "params": count(cnn._sector_net), "what": "one summary of all 64 sectors and the current orders"},
        {"id": "vec_feat", "name": "Dense (status)", "shape": [cnn.vec_net[0].out_features], "params": count(cnn.vec_net),
         "what": "one summary of time, weather and the fleet's status"},
        {"id": "actor", "name": "Actor MLP", "shape": [actor_layers[-1].out_features], "params": count(pol.mlp_extractor.policy_net),
         "what": "the policy's hidden layer: turns the summary into preferences"},
        {"id": "logits", "name": "Actor head", "shape": [int(sum(brain.nvec))], "params": count(pol.action_net),
         "what": f"{len(brain.nvec)} choices = (sector of 64, mode) for each of the {N_SLOTS} unit slots, "
         "+ the keep bonus, then the env's mask"},
        {"id": "critic", "name": "Critic MLP", "shape": [critic_layers[-1].out_features],
         "params": count(pol.mlp_extractor.value_net) + (0 if pol.share_features_extractor else count(brain.critic_cnn)),
         "what": "its own CNN + hidden layer (D208): judges the situation, not the order"},
        {"id": "value", "name": "V(s)", "shape": [1], "params": count(pol.value_net),
         "what": "expected discounted reward from here (how bad the rest of the fire will be)"},
    ]  # fmt: skip


def _architecture_unit(brain: _Brain, grid_shape: tuple, vec_size: int) -> list[dict]:
    """The unit-centric actor's layers (same ids as `_architecture`, so the viewer draws them in the same places)."""
    head, pol = brain.unit_head, brain.pol
    count = lambda *ms: int(sum(p.numel() for m in ms for p in m.parameters()))  # noqa: E731
    c, n, _ = grid_shape
    critic_layers = [m for m in pol.mlp_extractor.value_net if hasattr(m, "out_features")]
    hidden = head.score_out[1].out_features
    return [
        {"id": "grid", "name": "Map input", "shape": [c, n, n], "params": 0,
         "what": "14 channels the simulator gives: fire, water, lines, terrain, value, threat, units, what the drones saw"},
        {"id": "vec", "name": "Status input", "shape": [vec_size], "params": 0,
         "what": "time, wind now and forecast, fuel moisture, and every unit's position, status, water, fuel and order"},
        {"id": "conv1", "name": "Conv 3×3 (× 2, with x / y)", "shape": [head.trunk[0].out_channels, n, n],
         "params": count(head.trunk), "what": "two 3×3 convolutions over the 14 channels plus 2 coordinate channels "
         "(x, y), so every cell also knows where it is: fire edges, wet cells, slopes next to fire (shown: the first)"},
        {"id": "sector", "name": "Sector conv", "shape": [head.sector_net[0].out_channels, SECTORS_PER_SIDE, SECTORS_PER_SIDE],
         "params": count(head.sector_net), "what": "kernel = stride = one sector: cell i describes exactly the sector i "
         "an order points at"},
        {"id": "grid_feat", "name": "Around each unit", "shape": [head.crop_fc[0].out_features],
         "params": count(head.crop_net, head.crop_fc), "what": f"a square of {head.crop_span:g} × the window side cut "
         f"out around EACH unit ({head.crop_cells} × {head.crop_cells} samples), 2 strided convs + a dense layer: what "
         "is near this unit (shown: the mean over the units on the map)"},
        {"id": "vec_feat", "name": "Unit vector", "shape": [head.unit_net[2].out_features], "params": count(head.unit_net),
         "what": "one vector per unit: what is around it + its own status + which slot it is + time, wind and a "
         "summary of all sectors (shown: the mean over the units on the map)"},
        {"id": "actor", "name": "Sector scorer", "shape": [hidden],
         "params": count(head.score_s, head.score_u, head.score_r, head.score_out),
         "what": "scores every (unit, sector) pair from the sector's features, the unit vector and where the sector is "
         "from the unit (dx, dy, distance, is it my current sector); the same weights for every unit and sector "
         "(shown: its hidden layer at each unit's chosen sector, mean over units)"},
        {"id": "logits", "name": "Actor head", "shape": [int(sum(brain.nvec))], "params": count(head.mode_net),
         "what": f"{len(brain.nvec)} choices = (sector of 64, mode) for each of the {N_SLOTS} unit slots: the 64 sector "
         "scores + the mode scores (a small MLP on the unit vector), then the env's mask; no keep bonus"},
        {"id": "critic", "name": "Critic MLP", "shape": [critic_layers[-1].out_features],
         "params": count(pol.mlp_extractor.value_net) + (0 if pol.share_features_extractor else count(brain.critic_cnn)),
         "what": "R1's critic, unchanged: its own SectorCNN + hidden layer; judges the situation, not the order"},
        {"id": "value", "name": "V(s)", "shape": [1], "params": count(pol.value_net),
         "what": "expected discounted reward from here (how bad the rest of the fire will be)"},
    ]  # fmt: skip


# ---------------------------------------------------------------- the whole episode


def _make_env(tile: str) -> WildfireEnv:
    """An env whose split holds `tile` (train or val; the frozen test tiles never appear in the viewer)."""
    for split in ("train", "val"):
        env = WildfireEnv(record=False, policy_name="ppo", split=split)
        if any(t.tile_id == tile for t in env.tiles):
            return env
    raise SystemExit(
        f"tile {tile!r} is not a train or validation tile (the test set never appears in the viewer)"
    )


def _gae(rewards: np.ndarray, values: np.ndarray, last_value: float, terminated: bool, lam: float):
    """TD errors, GAE advantages and Monte-Carlo returns of one episode, as PPO computes them (γ from the contract).

    A truncated episode (6 h limit) is bootstrapped with V of its last observation; a terminated one is not."""
    n = len(rewards)
    nxt = np.append(values[1:], 0.0 if terminated else last_value)
    delta = rewards + GAMMA * nxt - values
    adv, ret = np.zeros(n), np.zeros(n)
    a = g = 0.0
    for i in reversed(range(n)):
        a = delta[i] + GAMMA * lam * a
        g = rewards[i] + GAMMA * g
        adv[i], ret[i] = a, g
    return delta, adv, ret


def _explain(
    model: str,
    tile: str | None,
    seed: int,
    hour: float | None,
    out_dir: Path | None = None,
    label: str = "ppo",
    spec: dict | None = None,
    run_id: str | None = None,
) -> Path:
    """Play one episode with the model, write the brain trace, return its path. See the module docstring.

    `label` names the model in the run id, so traces of two models on the same fire do not overwrite each other.
    `spec` (a frozen validation scenario, loaded by the caller) replays that exact fire the way
    `scripts/record_validation_replays.py` records it, and the run id is then `<spec id>_<label>` like its episode.
    `run_id` names the trace after an existing episode instead (e.g. the demo replays `<fire>_<label>_demo1207`)."""
    started = time.perf_counter()
    model_path = Path(model)
    zip_path = model_path if model_path.suffix == ".zip" else model_path.with_suffix(".zip")
    run_dir = zip_path.parent if (zip_path.parent / "config.yaml").exists() else zip_path.parent.parent
    get_policy(
        f"ppo:{model_path.with_suffix('').as_posix()}"
    )  # the loader's contract check (D223) refuses old models
    brain = _Brain(zip_path)
    story = _training_story(run_dir)
    scale = _reward_scale(run_dir, story)
    lam = float(((story.get("settings") or {}).get("ppo") or {}).get("gae_lambda") or 0.95)
    teacher_name = str(((story.get("settings") or {}).get("bc") or {}).get("teacher") or "nearest")
    teacher = get_policy(teacher_name)

    if spec is not None:  # record_validation_replays.record: the spec's own seed, start hour set by the caller
        tile, seed = spec["tile"], int(spec["sim_seed"])
        env = _make_env(tile)
        obs, _ = env.reset(seed=seed, options={"spec": {**spec, **({"start_hour": hour} if hour is not None else {})}})
    else:
        env = _make_env(tile)
        options: dict = {
            "true_north": True,
            "tile_id": tile,
        }  # make_sample_episode.demo_options: live = replay = trace
        if hour is not None:
            options["start_hour"] = float(hour)
        obs, _ = env.reset(seed=seed, options=options)
    rng = np.random.default_rng(seed)
    first = obs["grid"]
    # Channels that never change in this episode are written once (terrain, value, non-fuel): checked at the end.
    static_candidates = {int(Channel.NONFUEL), int(Channel.ELEVATION), int(Channel.SLOPE), int(Channel.VALUE)}
    decisions, rewards, info = [], [], {}
    terminated = truncated = False
    while not (terminated or truncated):
        step = _decision(brain, env, obs, teacher, rng, static_candidates)
        step["k"] = len(decisions)
        static_candidates = {c for c in static_candidates if np.array_equal(obs["grid"][c], first[c])}
        obs, reward, terminated, truncated, info = env.step(np.asarray(step["action"], dtype=np.int64))
        step["reward"] = _r(reward, 5)
        step["info"] = {k: _r(info[k], 3) for k in ("burned_ha", "value_lost", "flight_min") if k in info}
        decisions.append(step)
        rewards.append(reward)
        print(
            f"  decision {step['k']:2d}  t={step['t']:3d} min  V={step['value_scaled'] / scale:+.3f}  r={reward:+.4f}"
        )
    if static_candidates != {
        int(Channel.NONFUEL),
        int(Channel.ELEVATION),
        int(Channel.SLOPE),
        int(Channel.VALUE),
    }:
        raise RuntimeError(f"a channel thought static changed during the episode: {static_candidates}")
    with brain.torch.no_grad():
        _, last_v = brain.value(*brain._tensors(obs))
    values = np.array([d["value_scaled"] for d in decisions]) / scale  # env units, like the rewards
    delta, adv, ret = _gae(np.array(rewards), values, float(last_v.item()) / scale, bool(terminated), lam)
    for d, v, td, a, g in zip(decisions, values, delta, adv, ret, strict=True):
        d.update(value=_r(v, 5), td=_r(td, 5), advantage=_r(a, 5), ret=_r(g, 5))

    # The id of the same scenario's episode: make_sample_episode.py (tile + seed) or record_validation_replays.py (spec)
    if run_id is None:
        run_id = f"{spec['id']}_{label}" if spec is not None else f"{env.window.tile_id}_{label}_s{seed}"
    names = [c.name.lower() for c in Channel]
    trace = {
        "format": "brain-trace",
        "format_version": _TRACE_FORMAT,
        "contract_version": CONTRACT_VERSION,
        "run_id": run_id,
        "created": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "scenario": {"tile": tile, "seed": seed, "start_hour": float(env.scenario.start_hour),
                     **({"spec": spec["id"]} if spec is not None else {})},
        "model": {
            "path": zip_path.relative_to(_ROOT).as_posix()
            if zip_path.is_relative_to(_ROOT)
            else zip_path.name,
            "label": label,
            "kind": brain.kind,  # "sector" (SectorCNN actor) or "unit" (unit-centric actor)
            "teacher": teacher_name,
            "reward_scale": scale,
            "gamma": GAMMA,
            "gae_lambda": lam,
            "keep_weight": [_r(w, 3) for w in brain.keep_weight],
            "layers": _architecture(brain, first.shape, obs["vec"].shape[0]),
        },  # fmt: skip
        "grid_side": int(first.shape[1]),
        "sectors_per_side": SECTORS_PER_SIDE,
        "channels": names,
        "static": {str(c): _q8(first[c]) for c in sorted(static_candidates)},
        "ending": {
            "terminated": bool(terminated),
            "truncated": bool(truncated),
            "escaped": bool(info.get("escaped", False)),
            "fire_out": bool(info.get("fire_out", False)),
            "minutes": int(env.t),
            "burned_ha": _r(info.get("burned_ha", 0.0), 2),
            "value_lost": _r(info.get("value_lost", 0.0), 1),
            "return": _r(float(np.sum(rewards)), 4),
        },  # fmt: skip
        "decisions": decisions,
        "training": story,
    }
    out = Path(out_dir) if out_dir else _OUT
    out.mkdir(parents=True, exist_ok=True)
    path = out / f"{run_id}.json.gz"
    path.write_bytes(gzip.compress(json.dumps(trace, separators=(",", ":")).encode("utf-8"), compresslevel=9))
    index_path = out / "index.json"
    index = [e for e in (_read_json(index_path) or []) if e.get("run_id") != run_id]
    # scenario: the fire, shared by every model's trace of it (the viewer's map picker); ending: how this model did
    scenario = spec["id"] if spec is not None else f"{env.window.tile_id}_s{seed}"
    index.append({"run_id": run_id, "model": trace["model"]["path"], "label": label, "scenario": scenario,
                  "map": env.window.tile_id, "training_run": story["run"], "smoke": story["smoke"],
                  "decisions": len(decisions), "created": trace["created"], "ending": trace["ending"]})  # fmt: skip
    index_path.write_text(json.dumps(index, indent=1), encoding="utf-8", newline="\n")
    size = path.stat().st_size / 1e6
    print(
        f"brain trace: {path} ({size:.1f} MB, {len(decisions)} decisions, {time.perf_counter() - started:.0f} s)"
    )
    return path
