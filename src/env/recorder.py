"""Episode recorder: writes what the viewer plays (episode format v2, `docs/audit/simv2/phase4_design.md` §4) + the map
file it needs.

Episode file (gzipped JSON), format v2 since Phase 4g (D122):
    {"format_version": 2, "contract_version": 2,
     "header": {run_id, policy, seed, sim_version, config_hash, git_commit, map {...}, start_hour, frame_min,
                decision_every_min, max_min, weather, fleet, places, statuses, + map_id and config (v1 keys)},
     "frames": [{"t", "fire": [[cell_index, STATE], ...only changes], "units", "events", "wind", "metrics",
                 "decision" (decision minutes only)}],
     "ending": {"t", "reason": fire_out | escaped | time_limit, "escape_cells", "burned_ha", "value_lost", ...}}
One frame per physics minute. Frame 0's "fire" lists the differences from the static map (i.e. the ignition cells).
Positions in metres from the window's top-left corner (x east, y south). Each unit carries `path`: the polyline it
moved along during the minute that ends at this frame (it ends at x, y), so the viewer never routes a unit (D98).

Map file (plain JSON, served as GET /api/maps/{id} later): meta + static layers of the
episode's window as flat row-major lists — what the 3D viewer turns into terrain and trees.
"""

from __future__ import annotations

import gzip
import json
from pathlib import Path

import numpy as np

from src.contract import CELL_SIZE_M, CELL_STATE_NAMES, CONTRACT_VERSION, EPISODE_FORMAT_VERSION, CellState
from src.mapprep.tilemap import TileMap


class EpisodeRecorder:
    """Collects frames during an episode; `save()` writes the gzipped JSON.

    The env builds the header (it knows the map, fleet and places), calls `record` once per physics minute,
    `decide` when the commander gives orders (adds `decision` to the frame of that minute) and `finish` at the end."""

    def __init__(self, header: dict, initial: np.ndarray):
        self.header = header
        self.frames: list[dict] = []
        self.ending: dict | None = None
        # Baseline = the static map (everything UNBURNED except non-fuel), so frame 0 shows the ignitions.
        self._prev = np.where(initial == CellState.NONFUEL, CellState.NONFUEL, CellState.UNBURNED).astype(
            np.uint8
        )

    def record(
        self,
        t: int,
        state: np.ndarray,
        units: list[dict],
        events: list[dict],
        wind: dict,
        metrics: dict,
    ) -> None:
        changed = np.flatnonzero(state.ravel() != self._prev.ravel())
        fire = [[int(i), CELL_STATE_NAMES[int(state.flat[i])]] for i in changed]
        self._prev = state.copy()
        self.frames.append(
            {
                "t": int(t),
                "fire": fire,
                "units": units,
                "events": events,
                "wind": wind,
                "metrics": metrics,
            }
        )

    def decide(self, decision: dict) -> None:
        """The commander's orders at the minute of the last frame (a decision minute)."""
        self.frames[-1]["decision"] = decision

    def finish(self, ending: dict) -> None:
        """How the episode ended (written once, at the last step)."""
        self.ending = ending

    def to_dict(self) -> dict:
        return {
            "format_version": EPISODE_FORMAT_VERSION,
            "contract_version": CONTRACT_VERSION,
            "header": self.header,
            "frames": self.frames,
            "ending": self.ending,
        }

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
