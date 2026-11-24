"""Contract v2 checks: values from PROJECT.md §5/§10, pooling geometry, and the frozen v1 TypeScript mirror."""

from scripts.check_contract_sync import compare
from src import contract as C
from src.config import load_config


def test_contract_values():
    assert C.CONTRACT_VERSION == 2
    assert C.POOL == 2 and C.WINDOW_CELLS_V1 == 128
    assert C.obs_cells(128) == 64 and C.obs_cells(192) == 96
    assert "escape" in C.REWARD_TERMS and "escaped" in C.INFO_KEYS and "escape" in C.EVENT_TYPES
    assert C.N_SECTORS == 64 and C.SECTORS_PER_SIDE == 8
    assert C.EPISODE_MAX_MIN == 360
    assert C.N_CHANNELS == 14
    assert C.ACTION_NVEC_V1 == [64, 3, 64, 3, 64, 4, 64, 4, 64, 3, 64, 3]
    assert C.CELL_STATE_NAMES == ["UNBURNED", "BURNING", "BURNED", "WET", "FIREBREAK", "NONFUEL"]


def test_sector_helpers_round_trip():
    for n in (96, 128, 160, 192, 256):  # the agent grid and every candidate window
        for sector in range(C.N_SECTORS):
            r0, r1, c0, c1 = C.sector_bounds(sector, n)
            assert r1 - r0 == c1 - c0 == n // 8
            assert C.sector_of_cell(r0, c0, n) == sector
            assert C.sector_of_cell(r1 - 1, c1 - 1, n) == sector
    assert C.cell_index(1, 2, 128) == 130


def test_pooling_blocks_never_straddle_a_sector():
    """Every 2 × 2 block of the agent grid lies inside ONE window sector, so a policy reading the pooled grid and the
    unit scripts acting on the window agree on which sector a cell is in."""
    from src.env.observation import Pooler

    for n in (128, 192):
        pooler = Pooler(n)
        for r in range(n):
            block = pooler.block_of(r, r)
            assert C.sector_of_cell(r, r, n) == C.sector_of_cell(*block, C.obs_cells(n))


def test_pooling_keeps_a_single_burning_cell_and_averages_the_rest():
    import numpy as np

    from src.env.observation import Pooler

    pooler = Pooler(128)
    layer = np.zeros((128, 128), dtype=np.float32)
    layer[5, 7] = 1.0
    assert pooler.pool(C.Channel.BURNING, layer)[2, 3] == 1.0  # max-pooled: still visible
    assert pooler.pool(C.Channel.BURNED, layer)[2, 3] == 0.25  # mean-pooled: one of four cells


def test_window_must_split_into_8_sectors():
    import pytest

    with pytest.raises(ValueError):
        C.sector_cells(100)
    with pytest.raises(ValueError):
        C.obs_cells(136)  # 136 / 2 = 68 does not split into 8 sectors


def test_python_and_typescript_contract_in_sync():
    assert compare() == []


def test_config_value_weights_match_contract_defaults():
    cfg = load_config()
    # D216 (Phase 5): the land values are config numbers (CLAUDE.md "Numbers live in configs") and changed; the contract's
    # v1 constant is what the frozen viewer and the built tiles hold (= `value_weights_built`). Same value classes.
    assert set(cfg["tiles"]["value_weights"]) == set(C.VALUE_WEIGHTS_V1)
    assert cfg["tiles"]["value_weights_built"] == C.VALUE_WEIGHTS_V1
    # default fleet = the fixed D103 fleet 3 · 4 · 0 · 3 (no hand crews), also the override of every episode (4d)
    assert cfg["units"]["fleet"] == {"heli": 3, "engine": 4, "handcrew": 3, "drone": 3}
    assert cfg["units"]["fleet_override"] == "3,4,3,3"
