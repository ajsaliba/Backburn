"""The live server accepts only plain ids of existing tiles (D251, docs/security/threat-model.md)."""

import pytest

from src.server.live import _tile_dir


def _make_tile(maps_dir, name):
    (maps_dir / name).mkdir()
    (maps_dir / name / "meta.json").write_text("{}", encoding="utf-8")


def test_existing_tile_id_is_accepted(tmp_path):
    _make_tile(tmp_path, "chouf_01")
    assert _tile_dir(tmp_path, "chouf_01") == tmp_path / "chouf_01"


@pytest.mark.parametrize("name", ["../chouf_01", "..", "chouf_01/../x", "/etc", r"C:\maps", "", "nope_99", 7, None])
def test_paths_and_unknown_tiles_are_refused(tmp_path, name):
    _make_tile(tmp_path, "chouf_01")
    (tmp_path / "x").mkdir()
    with pytest.raises(ValueError, match="unknown tile"):
        _tile_dir(tmp_path, name)
