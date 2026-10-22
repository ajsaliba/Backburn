"""Learning-side helpers (src/agents): the compact observation must give the network exactly the contract grid."""

import numpy as np
import pytest

from src.env.wildfire_env import WildfireEnv


def test_compact_obs_rebuilds_the_contract_grid():
    """uint8 + float16 transport (Phase 2 speed work): binary channels exact, fractions within float16 rounding."""
    torch = pytest.importorskip("torch")
    from src.agents.compact_obs import CompactObs
    from src.agents.features import GridVecExtractor

    env = CompactObs(WildfireEnv(map_source="synthetic"))
    raw, _ = env.env.reset(seed=3)
    small = env.observation(raw)
    extractor = GridVecExtractor(env.observation_space)
    rebuilt = extractor.grid({k: torch.as_tensor(np.asarray(v))[None] for k, v in small.items()})[0].numpy()
    assert rebuilt.shape == raw["grid"].shape
    assert np.abs(rebuilt - raw["grid"]).max() <= 1e-3  # float16 has ~3 significant digits on 0..1
    assert small["grid_bin"].nbytes + small["grid_frac"].nbytes < 0.45 * raw["grid"].nbytes
