"""Brain trace (D241): the pure parts of src/agents/_explain.py, without PyTorch.

The network-dependent part checks itself while it runs: every traced order must equal the model's own
`predict(deterministic=True)` (`_Brain.check`), and the viewer checks every traced order against the episode's recorded
decision log (`traceMatches` in web/src/components/BrainPanel.tsx). An end-to-end run needs a trained model: set
WILDFIRE_BRAIN_MODEL=experiments/<run>/model (and WILDFIRE_BRAIN_LABEL=U1b for the unit-centric model) to run
`test_explain_end_to_end`.
"""

from __future__ import annotations

import base64
import gzip
import json
import os

import numpy as np
import pytest

from src.agents._explain import _evidence, _gae, _pool2, _q8
from src.contract import GAMMA, N_SLOTS, VEC_GLOBAL_FIELDS, VEC_UNIT_FIELDS, Channel


def test_gae_matches_a_hand_computation():
    """δ, GAE and returns of a 3-step episode, written out by hand (γ from the contract, λ = 0.5)."""
    r = np.array([-1.0, 0.0, -2.0])
    v = np.array([-2.0, -1.5, -1.0])
    lam = 0.5
    # truncated (6 h limit): bootstrap with V(s_T) = -0.5
    delta, adv, ret = _gae(r, v, last_value=-0.5, terminated=False, lam=lam)
    d = [r[0] + GAMMA * v[1] - v[0], r[1] + GAMMA * v[2] - v[1], r[2] + GAMMA * -0.5 - v[2]]
    a2 = d[2]
    a1 = d[1] + GAMMA * lam * a2
    a0 = d[0] + GAMMA * lam * a1
    np.testing.assert_allclose(delta, d)
    np.testing.assert_allclose(adv, [a0, a1, a2])
    np.testing.assert_allclose(ret, [r[0] + GAMMA * (r[1] + GAMMA * r[2]), r[1] + GAMMA * r[2], r[2]])
    # terminated (fire out / escaped): no bootstrap after the last step
    delta_t, _, _ = _gae(r, v, last_value=-0.5, terminated=True, lam=lam)
    assert delta_t[-1] == pytest.approx(r[2] - v[2])


def test_q8_round_trip_is_within_one_step():
    """The lossy 8-bit encoding the viewer decodes: error ≤ half a step of (hi - lo) / 255."""
    rng = np.random.default_rng(0)
    a = rng.normal(size=(14, 8)).astype(np.float32)
    lo, hi, b64 = _q8(a)
    back = lo + np.frombuffer(base64.b64decode(b64), dtype=np.uint8).reshape(a.shape) * (hi - lo) / 255
    assert np.abs(back - a).max() <= (hi - lo) / 255 / 2 + 1e-5
    flat = _q8(np.zeros(4))  # a constant array must not divide by zero
    assert flat[2] == base64.b64encode(bytes(4)).decode()


def test_pool2_averages_two_by_two_blocks():
    a = np.arange(16, dtype=float).reshape(4, 4)
    np.testing.assert_allclose(_pool2(a), [[2.5, 4.5], [10.5, 12.5]])


def test_evidence_shares_sum_to_one_and_name_every_input():
    """Every grid channel, the four status-vector groups, the unit's own block and the other units, summing to 1."""
    by_channel = np.arange(1, len(Channel) + 1, dtype=float)
    by_field = np.ones(len(VEC_GLOBAL_FIELDS) + N_SLOTS * len(VEC_UNIT_FIELDS))
    shares = _evidence(by_channel, by_field, slot=2)
    assert sum(shares.values()) == pytest.approx(1.0, abs=1e-3)
    assert {c.name.lower() for c in Channel} <= set(shares)
    assert {
        "time & daylight",
        "wind now",
        "wind forecast",
        "fuel moisture",
        "own status",
        "other units",
    } <= set(shares)
    assert list(shares.values()) == sorted(
        shares.values(), reverse=True
    )  # largest first, as the viewer lists them
    own = len(VEC_UNIT_FIELDS) / (by_channel.sum() + by_field.sum())  # its own block: one 1 per field
    assert shares["own status"] == pytest.approx(own, abs=1e-3)


def test_sample_episode_refuses_an_unknown_policy_spec():
    """make_sample_episode accepts rules and `<loader>:<path>` specs; anything else is a clear argparse error."""
    import argparse

    from scripts.make_sample_episode import _policy_spec

    assert _policy_spec("nearest") == "nearest"
    with pytest.raises(argparse.ArgumentTypeError):
        _policy_spec("no_such_rule")


@pytest.mark.slow
@pytest.mark.skipif(
    not os.environ.get("WILDFIRE_BRAIN_MODEL"), reason="needs a trained model: WILDFIRE_BRAIN_MODEL"
)
def test_explain_end_to_end(tmp_path):
    """A whole traced episode: one decision per 5 minutes, probabilities after the mask, orders = model.predict."""
    pytest.importorskip("sb3_contrib")
    from src.agents._explain import _explain

    label = os.environ.get("WILDFIRE_BRAIN_LABEL", "ppo")  # e.g. U1b for the unit-centric model
    path = _explain(os.environ["WILDFIRE_BRAIN_MODEL"], "chouf_01", 13, 9.0, out_dir=tmp_path, label=label)
    trace = json.loads(gzip.decompress(path.read_bytes()))
    assert trace["format"] == "brain-trace" and trace["decisions"]
    assert trace["run_id"].endswith(f"_{label}_s13") and trace["model"]["label"] == label
    for k, d in enumerate(trace["decisions"]):
        assert d["t"] == 5 * k
        for u in d["units"]:
            assert sum(u["sector_probs"]) == pytest.approx(1.0, abs=2e-3)
            assert u["sector_probs"][u["sector"]] == max(u["sector_probs"])  # the order is the arg-max
            assert u["sector_probs"][u["sector"]] > 0  # never a masked sector
    assert json.loads((tmp_path / "index.json").read_text())[0]["run_id"] == trace["run_id"]


def test_unit_head_trace_returns_the_heads_own_logits_and_removes_its_hooks():
    """The unit-centric actor (U1b, src/agents/_unitnet.py) is traced through its own forward pass with hooks.

    An untrained head (random weights, no model file) is enough: the traced logits must be the head's own output (so
    the trace explains the real orders), no hook may stay behind, and the per-unit layers are averaged over the
    PRESENT units only (absent slots are all zeros in `vec` and must not dilute the picture)."""
    torch = pytest.importorskip("torch")
    import gymnasium as gym

    from src.agents._explain import _Brain
    from src.agents._unitnet import _UnitHead
    from src.agents.network import _slot_field_indices
    from src.contract import ACTION_NVEC, N_CHANNELS

    side = 96
    vec_size = len(VEC_GLOBAL_FIELDS) + N_SLOTS * len(VEC_UNIT_FIELDS)
    space = gym.spaces.Dict({
        "grid": gym.spaces.Box(0.0, 1.0, (N_CHANNELS, side, side), np.float32),
        "vec": gym.spaces.Box(-1.0, 1.0, (vec_size,), np.float32),
    })  # fmt: skip
    torch.manual_seed(0)
    head = _UnitHead(space, list(ACTION_NVEC)).eval()
    brain = _Brain.__new__(_Brain)  # no model file: only what _forward_unit reads
    brain.torch, brain.unit_head, brain.kind = torch, head, "unit"
    brain.nvec = [int(n) for n in ACTION_NVEC]
    brain.starts = np.cumsum([0, *brain.nvec])

    rng = np.random.default_rng(1)
    grid = torch.as_tensor(rng.random((1, N_CHANNELS, side, side), dtype=np.float32))
    vec = np.zeros((1, vec_size), np.float32)
    present = [0, 4]  # two units on the map, the other 11 slots absent
    status = [f for f in VEC_UNIT_FIELDS if f.startswith("status_")][0]
    for slot in present:
        vec[0, _slot_field_indices(status)[slot]] = 1.0
        vec[0, _slot_field_indices("x")[slot]] = rng.random()
        vec[0, _slot_field_indices("y")[slot]] = rng.random()
    vec = torch.as_tensor(vec)
    mask = np.ones(int(sum(brain.nvec)), dtype=bool)

    with torch.no_grad():
        out = brain.forward(grid, vec, mask)
        own = head({"grid": grid, "vec": vec})
    torch.testing.assert_close(out["raw"], own)  # the very logits the policy plays
    assert all(not m._forward_hooks for m in head.modules())  # hooks removed
    assert out["sector"].shape == (1, 64, 8, 8) and out["conv1"].shape[-1] == side
    assert float(out["bonus"].abs().sum()) == 0.0  # no keep bonus in this network
    caught = {}
    hook = head.unit_net.register_forward_hook(lambda _m, _i, o: caught.__setitem__("u", o))
    with torch.no_grad():  # the per-slot unit vectors, to check the mean is over the two present slots only
        head({"grid": grid, "vec": vec})
    hook.remove()
    torch.testing.assert_close(out["vec_feat"], caught["u"][:, present].mean(dim=1))
    probs = out["logp"].exp()
    for a, b in zip(brain.starts[:-1], brain.starts[1:], strict=True):
        assert float(probs[0, a:b].sum()) == pytest.approx(1.0, abs=1e-5)  # 26 proper distributions
    assert brain.held_sectors(vec)[:5] == [0, None, None, None, 0]  # present slots hold sector 0 (A1), absent None
