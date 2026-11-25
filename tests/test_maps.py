"""TileMap, synthetic maps and map variation."""

import numpy as np
import pytest

from src.config import load_config
from src.mapprep.build_tile import water_layers
from src.mapprep.synthetic import BUILT, TREE, WATER, procedural_map, uniform_map
from src.mapprep.tilemap import TileMap
from src.mapprep.variation import rotate_bearing, vary


@pytest.fixture(scope="module")
def cfg():
    return load_config()


@pytest.fixture(scope="module")
def fuel_keys(cfg):
    return list(cfg["fire"]["fuel_models"])


def test_landcover_mapping_gives_fuel_value_and_nonfuel(cfg, fuel_keys):
    tile = procedural_map(96, seed=3, cfg=cfg, fuel_keys=fuel_keys)
    assert np.all(tile.fuel[tile.landcover == WATER] == -1)  # water never burns
    village = cfg["tiles"]["value_weights"]["village"]
    assert np.all(
        tile.value[tile.landcover == BUILT] == village
    )  # villages are worth the configured value (45, D216)
    assert np.all(tile.fuel[tile.landcover == TREE] == fuel_keys.index("FM10"))
    assert tile.dip_site.any() or tile.water_point.any()


def test_procedural_map_is_reproducible(cfg, fuel_keys):
    a = procedural_map(64, seed=11, cfg=cfg, fuel_keys=fuel_keys)
    b = procedural_map(64, seed=11, cfg=cfg, fuel_keys=fuel_keys)
    assert np.array_equal(a.elevation, b.elevation) and np.array_equal(a.landcover, b.landcover)


def test_crop_and_save_load_round_trip(tmp_path, cfg, fuel_keys):
    tile = procedural_map(96, seed=1, cfg=cfg, fuel_keys=fuel_keys)
    window = tile.crop(10, 20, 64)
    assert window.shape == (64, 64)
    assert np.array_equal(window.elevation, tile.elevation[10:74, 20:84])
    window.save(tmp_path / "w")
    loaded = TileMap.load(tmp_path / "w")
    assert np.array_equal(loaded.fuel, window.fuel) and loaded.fuel_keys == fuel_keys
    with pytest.raises(ValueError):
        tile.crop(90, 0, 64)


def test_rotate_bearing_matches_rot90_and_flip(cfg, fuel_keys):
    # A plane rising to the east: after one counter-clockwise rot90 it must rise to the north.
    tile = uniform_map(32, 30, cfg, fuel_keys, slope_deg=10, upslope_bearing_deg=90.0)
    rotated = tile.transformed(1, False)
    assert rotated.elevation[0, 16] > rotated.elevation[-1, 16]  # north (row 0) is now higher
    assert rotate_bearing(90.0, 1, False) == 0.0
    flipped = tile.transformed(0, True)
    assert flipped.elevation[16, 0] > flipped.elevation[16, -1]  # west is now higher
    assert rotate_bearing(90.0, 0, True) == 270.0


def test_variation_changes_load_and_terrain_but_not_landcover_counts(cfg, fuel_keys):
    tile = procedural_map(64, seed=2, cfg=cfg, fuel_keys=fuel_keys)
    varied, k, flip = vary(tile, cfg["scenario"]["variation"], np.random.default_rng(0))
    assert sorted(np.unique(varied.landcover, return_counts=True)[1]) == sorted(
        np.unique(tile.landcover, return_counts=True)[1]
    )
    assert not np.allclose(varied.load_mult, 1.0)
    assert 0.6 < varied.load_mult.mean() < 1.4


def test_transform_point_follows_the_map_rotation_and_flip(cfg, fuel_keys):
    """A point marked on the map lands on the same cell after rot90/flip (also used for off-map bases)."""
    from src.mapprep.variation import transform_point

    tile = uniform_map(32, 30, cfg, fuel_keys)
    marker = np.zeros((32, 32))
    marker[5, 20] = 1.0  # row 5, col 20 → centre (x, y) = (615, 165) m
    for k in range(4):
        for flip in (False, True):
            moved = tile.transformed(k, flip)
            moved.elevation = np.rot90(marker, k)
            moved.elevation = np.fliplr(moved.elevation) if flip else moved.elevation
            r, c = np.argwhere(moved.elevation == 1.0)[0]
            x, y = transform_point(20.5 * 30, 5.5 * 30, k, flip, 32 * 30)
            assert (int(y // 30), int(x // 30)) == (r, c)


def test_real_tiles_are_north_up_and_not_mirrored():
    """North-up orientation: on the coastal Damour tile the sea is on the WEST and the land rises to the east."""
    from src.config import ROOT

    tile = TileMap.load(ROOT / "data" / "maps" / "damour_test")
    half = tile.shape[1] // 2
    water = tile.landcover == WATER
    assert water[:, :half].mean() > 5 * max(water[:, half:].mean(), 1e-3)  # sea west
    assert tile.elevation[:, half:].mean() > tile.elevation[:, :half].mean() + 100  # mountains east
    assert tile.meta["transform"][4] < 0  # row 0 = north (y decreases down the rows)


def test_water_layers_marks_villages_and_large_water(cfg):
    lc = np.full((40, 40), 20, dtype=np.uint8)
    lc[0:8, 0:8] = WATER  # 64 cells → dip site
    lc[30:33, 30:33] = BUILT
    water_point, dip_site = water_layers(lc, cfg["tiles"])
    assert dip_site[:8, :8].all() and water_point[31, 31]
