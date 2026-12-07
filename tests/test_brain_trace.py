"""Brain trace (D241): the pure parts of src/agents/_explain.py, without PyTorch.

The network-dependent part checks itself while it runs: every traced order must equal the model's own
`predict(deterministic=True)` (`_Brain.check`), and the viewer checks every traced order against the episode's recorded
decision log (`traceMatches` in web/src/components/BrainPanel.tsx). An end-to-end run needs a trained model: set
WILDFIRE_BRAIN_MODEL=experiments/<run>/model to run `test_explain_end_to_end`.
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

    path = _explain(os.environ["WILDFIRE_BRAIN_MODEL"], "chouf_01", 13, 9.0, out_dir=tmp_path)
    trace = json.loads(gzip.decompress(path.read_bytes()))
    assert trace["format"] == "brain-trace" and trace["decisions"]
    for k, d in enumerate(trace["decisions"]):
        assert d["t"] == 5 * k
        for u in d["units"]:
            assert sum(u["sector_probs"]) == pytest.approx(1.0, abs=2e-3)
            assert u["sector_probs"][u["sector"]] == max(u["sector_probs"])  # the order is the arg-max
            assert u["sector_probs"][u["sector"]] > 0  # never a masked sector
    assert json.loads((tmp_path / "index.json").read_text())[0]["run_id"] == trace["run_id"]
