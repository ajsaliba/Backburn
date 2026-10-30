"""The Unreal view's object catalog (unreal/WildfireSim/Content/Visuals/objects.json) must be complete and consistent.

The catalog describes how every real-world object looks (trees, houses, the helicopter, the engine, the drone,
flames) as assemblies of engine shapes at true size (docs/how-unreal-works.md section 5). Unreal reads it at
start-up; these checks catch a broken edit here instead of as a missing tree on screen. View only: nothing in
the physics reads this file.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
import yaml

from src import contract

ROOT = Path(__file__).resolve().parents[1]
CATALOG = ROOT / "unreal" / "WildfireSim" / "Content" / "Visuals" / "objects.json"
SHAPE_AXES = {"x", "y", "z"}


@pytest.fixture(scope="module")
def catalog() -> dict:
    return json.loads(CATALOG.read_text(encoding="utf-8"))


def _vec(value, n: int = 3) -> bool:
    return isinstance(value, list) and len(value) == n and all(isinstance(v, (int, float)) for v in value)


def test_schema_and_shapes(catalog):
    assert catalog["schema"] == 1
    for name, path in catalog["shapes"].items():
        assert path.startswith("/Engine/") or path.startswith("/Game/"), name


def test_every_part_is_well_formed(catalog):
    shapes = catalog["shapes"]
    for name, obj in catalog["objects"].items():
        assert obj["parts"], f"{name} has no parts"
        groups = obj.get("groups", {})
        for part in obj["parts"]:
            assert part["shape"] in shapes or part["shape"].startswith("/"), (name, part["shape"])
            assert _vec(part["center_m"]) and _vec(part["size_m"]), name
            assert all(s > 0 for s in part["size_m"]), name
            if "rotation_deg" in part:
                assert _vec(part["rotation_deg"]), name
            if "color" in part:
                assert _vec(part["color"]) and all(c >= 0 for c in part["color"]), name
            if "group" in part:
                assert part["group"] in groups, (name, part["group"])
        for group_name, group in groups.items():
            assert _vec(group["pivot_m"]), (name, group_name)
            if "spin_axis" in group:
                assert group["spin_axis"] in SHAPE_AXES, (name, group_name)


def test_burned_versions_exist(catalog):
    objects = catalog["objects"]
    for name, obj in objects.items():
        if "burned" in obj:
            assert obj["burned"] in objects, (name, obj["burned"])


def test_every_unit_type_has_a_model(catalog):
    names = set(
        contract.UNIT_TYPE_NAMES_V1
    )  # heli, crew, drone: the frozen Unreal viewer stays at v1 (D98, D102)
    assert set(catalog["units"]) == names
    for unit_type, unit in catalog["units"].items():
        assert unit["object"] in catalog["objects"], unit_type
        assert unit["length_m"] > 0 and unit["display_length_m"] >= unit["length_m"], unit_type


def test_every_worldcover_class_has_a_look(catalog):
    """Every land-cover code a tile can contain (configs/tiles.yaml) gets a ground colour and flame height."""
    tiles = yaml.safe_load((ROOT / "configs" / "tiles.yaml").read_text(encoding="utf-8"))
    cover = catalog["land_cover"]
    assert "default" in cover
    for code in tiles["landcover"]:
        entry = cover[str(code)]
        assert _vec(entry["ground_color"]) and entry["flame_height_m"] > 0, code
        total = sum(e["weight"] for e in entry.get("objects", []))
        if entry.get("objects_per_cell", 0) > 0:
            assert total > 0, code
        for e in entry.get("objects", []):
            assert e["object"] in catalog["objects"], (code, e["object"])
            lo, hi = e["scale"]
            assert 0 < lo <= hi, (code, e["object"])


def test_terrain_block(catalog):
    t = catalog["terrain"]
    assert isinstance(t["vertices_per_cell"], int) and 1 <= t["vertices_per_cell"] <= 8  # C++ clamps to 1..8
    assert 0 <= t["edge_jitter_cells"] <= 1.0  # beyond one cell, colours would come from the wrong place
    assert 0.05 <= t["edge_softness_cells"] <= 1.0 and 0 <= t["detail_noise"] < 0.5
    for key in ("burning_color", "burned_color", "wet_color", "firebreak_color"):
        assert _vec(t[key]), key


def test_fire_block(catalog):
    fire = catalog["fire"]
    for key in ("outer_color", "core_color", "light_color"):
        assert _vec(fire[key]), key
    assert _vec(fire["smoke_color"], 4)
    lo, hi = fire["lean_range"]
    assert 0 <= lo <= hi
    assert fire["tongues_per_cell"] >= 1 and fire["smoke_columns"] >= 0 and fire["light_count"] >= 0
