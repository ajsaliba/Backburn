"""Contract v1 checks: values from PROJECT.md §5/§10 and the Python ↔ TypeScript mirror."""

from scripts.check_contract_sync import compare
from src import contract as C
from src.config import load_config


def test_contract_v1_values():
    assert C.CONTRACT_VERSION == 1
    assert C.N_SECTORS == 64 and C.SECTORS_PER_SIDE == 8
    assert C.EPISODE_MAX_MIN == 360
    assert C.N_CHANNELS == 14
    assert C.ACTION_NVEC_V1 == [64, 3, 64, 3, 64, 4, 64, 4, 64, 3, 64, 3]
    assert C.CELL_STATE_NAMES == ["UNBURNED", "BURNING", "BURNED", "WET", "FIREBREAK", "NONFUEL"]


def test_sector_helpers_round_trip():
    for sector in range(C.N_SECTORS):
        r0, r1, c0, c1 = C.sector_bounds(sector)
        assert C.sector_of_cell(r0, c0) == sector
        assert C.sector_of_cell(r1 - 1, c1 - 1) == sector
    assert C.cell_index(1, 2) == 130


def test_python_and_typescript_contract_in_sync():
    assert compare() == []


def test_config_value_weights_match_contract_defaults():
    cfg = load_config()
    assert cfg["tiles"]["value_weights"] == C.VALUE_WEIGHTS_V1
    assert cfg["units"]["fleet"] == [C.UNIT_TYPE_NAMES[t] for t in C.V1_FLEET]
