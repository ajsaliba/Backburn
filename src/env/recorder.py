"""Episode recorder: writes what the viewer plays (PROJECT.md §10.2) + the map file it needs.

Episode file (gzipped JSON):
    {"contract_version": CONTRACT_VERSION (2 since 2026-10-22; layout still v1 until episode format v2, Phase 4),
     "header": {"map_id", "policy", "seed", "config", "start_hour"},
     "frames": [{"t", "fire": [[cell_index, STATE], ...only changes], "units", "events", "wind", "metrics"}]}
One frame per physics minute. Frame 0's "fire" lists the differences from the static map
(i.e. the ignition cells). Positions in metres from the window's top-left corner.

Map file (plain JSON, served as GET /api/maps/{id} later): meta + static layers of the
episode's window as flat row-major lists — what the 3D viewer turns into terrain and trees.
"""

from __future__ import annotations

import gzip
import json
from pathlib import Path

import numpy as np

from src.contract import CELL_SIZE_M, CELL_STATE_NAMES, CONTRACT_VERSION, UNIT_STATUS_NAMES, CellState
from src.mapprep.tilemap import TileMap


class EpisodeRecorder:
    """Collects frames during an episode; `save()` writes the gzipped JSON."""

    def __init__(
        self, map_id: str, policy: str, seed: int, config: dict, start_hour: float, initial: np.ndarray
    ):
        self.header = {
            "map_id": map_id,
            "policy": policy,
            "seed": seed,
            "config": config,
            "start_hour": start_hour,
            # The status vocabulary of this file (phase4_design §4): the viewer labels units from it (5 v1 + 3 in 4e).
            "statuses": list(UNIT_STATUS_NAMES),
        }
        self.frames: list[dict] = []
        # Baseline = the static map (everything UNBURNED except non-fuel), so frame 0 shows the ignitions.
        self._prev = np.where(initial == CellState.NONFUEL, CellState.NONFUEL, CellState.UNBURNED).astype(
            np.uint8
        )

    def record(
        self, t: int, state: np.ndarray, units: list[dict], events: list[dict], wind: dict, metrics: dict
    ) -> None:
        changed = np.flatnonzero(state.ravel() != self._prev.ravel())
        fire = [[int(i), CELL_STATE_NAMES[int(state.flat[i])]] for i in changed]
        self._prev = state.copy()
        self.frames.append(
            {"t": int(t), "fire": fire, "units": units, "events": events, "wind": wind, "metrics": metrics}
        )

    def to_dict(self) -> dict:
        return {"contract_version": CONTRACT_VERSION, "header": self.header, "frames": self.frames}

    def save(self, path: Path) -> Path:
        path.parent.mkdir(parents=True, exist_ok=True)
        with gzip.open(path, "wt", encoding="utf-8") as fh:
            json.dump(self.to_dict(), fh, separators=(",", ":"))
        return path


def map_to_json(window: TileMap, map_id: str, extra: dict | None = None) -> dict:
    """Static layers of a window for the viewer (flat row-major lists, compact numbers)."""
    h, w = window.shape
    layers = {
        "elevation": np.round(window.elevation, 1).ravel().tolist(),
        "landcover": window.landcover.astype(int).ravel().tolist(),
        "fuel": window.fuel.astype(int).ravel().tolist(),
        "canopy": np.round(window.canopy, 2).ravel().tolist(),
        "value": np.round(window.value, 1).ravel().tolist(),
        "water_point": window.water_point.astype(int).ravel().tolist(),
        "dip_site": window.dip_site.astype(int).ravel().tolist(),
    }
    meta = {k: v for k, v in window.meta.items() if isinstance(v, (str, int, float, bool, list))}
    return {
        "id": map_id,
        "name": window.meta.get("name", map_id),
        "size": [h, w],
        "cell_m": CELL_SIZE_M,
        "bbox": [0.0, 0.0, w * CELL_SIZE_M, h * CELL_SIZE_M],
        "fuel_keys": window.fuel_keys,
        "meta": dict(meta, **(extra or {})),
        "layers": layers,
    }


def save_map_json(window: TileMap, map_id: str, path: Path, extra: dict | None = None) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(map_to_json(window, map_id, extra), separators=(",", ":")), encoding="utf-8")
    return path
