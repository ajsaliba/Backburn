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

from src.config import config_hash
from src.contract import (
    CELL_AREA_HA,
    CELL_SIZE_M,
    CELL_STATE_NAMES,
    CONTRACT_VERSION,
    DECISION_EVERY_MIN,
    EPISODE_FORMAT_VERSION,
    EPISODE_MAX_MIN,
    MODES,
    UNIT_STATUS_NAMES,
    UNIT_TYPE_NAMES,
    CellState,
)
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


def start_recording(env) -> EpisodeRecorder:
    """A recorder for the episode the env just reset: the header and frame 0 (the ignition cells)."""
    recorder = EpisodeRecorder(episode_header(env), initial=env.fire.state)
    _record(recorder, env, [])
    return recorder


def record_minute(env, events: list[dict]) -> None:
    """Append the frame of the physics minute that just ended."""
    _record(env.recorder, env, events)


def _record(recorder: EpisodeRecorder, env, events: list[dict]) -> None:
    affected = int(np.isin(env.fire.state, [CellState.BURNING, CellState.BURNED]).sum())
    recorder.record(
        t=env.t,
        state=env.fire.state,
        units=[unit_entry(env, u) for u in env.units],
        events=events,
        wind={"speed": round(env.wind_speed, 2), "dir": round(env.wind_from, 1)},
        metrics={
            "burned_ha": round(affected * CELL_AREA_HA, 2),
            "value_lost": round(env.value_lost, 2),
            "water_used_L": round(env.water_used, 1),
            "flight_min": round(env.flight_min(), 1),
            "hour": round(env.hour, 3),
            # v2 amendment (D172, no version bump): the longest flame on the front this minute, metres
            "flame_length_max_m": round(_flame_length_max_m(env), 2),
        },
    )


def _flame_length_max_m(env) -> float:
    """Byram flame length (m) at the hottest burning cell now: the same number as `info["flame_length_max_m"]`
    (fireline intensity per cell from the fire grid, Byram coefficients from `fire.fireline`, D139). 0 when nothing burns."""
    rows, cols = np.nonzero(env.fire.state == CellState.BURNING)
    if not rows.size:
        return 0.0
    peak = float(env.fire.fireline_intensity(rows, cols).max())
    line = env.cfg["fire"]["fireline"]
    return line["byram_coefficient"] * peak ** line["byram_exponent"]


def unit_entry(env, unit) -> dict:
    """One unit in an episode frame (format v2, `EPISODE_UNIT_KEYS`): the frame dict with `water` as `water_L`, this
    minute's `path`, what it does (`reason`, `target`) and its fuel (helicopter fuel / drone battery minutes;
    null for ground units). Engines also carry `crew` (on foot, with its own path; null while aboard)."""
    entry = unit.to_frame([m.name for m in MODES[unit.unit_type]])
    entry["water_L"] = entry.pop("water")
    entry["path"] = unit.path()
    report = unit.report(env.t)
    entry["reason"], entry["target"] = report["reason"], report["target"]
    fuel = unit.fuel_left_min()  # the unit says whether it tracks fuel or battery (Unit.fuel_left_min)
    entry["fuel"] = None if fuel is None else round(fuel, 1)
    return entry


def episode_ending(env, truncated: bool, stopped: bool = False) -> dict:
    """How the episode ended (format v2 `ending`): the reason, the burning border cells of an escape and the
    totals. `stopped`: the recording script ended it early (no end was reached)."""
    reason = "stopped" if stopped else "escaped" if env.escaped else "time_limit" if truncated else "fire_out"
    state, last = env.fire.state, env.n_cells - 1
    border = np.zeros(state.shape, dtype=bool)
    border[[0, last], :] = True
    border[:, [0, last]] = True
    escape_cells = np.flatnonzero(border & (state == CellState.BURNING)) if env.escaped else []
    affected = int(np.isin(state, [CellState.BURNING, CellState.BURNED]).sum())  # = info["burned_ha"]
    return {
        "t": env.t,
        "reason": reason,
        "escape_cells": [int(i) for i in escape_cells],
        "burned_ha": round(affected * CELL_AREA_HA, 2),
        "value_lost": round(env.value_lost, 1),
        "crews_caught": int(env.crews_caught),
    }


def episode_header(env) -> dict:
    """Header of the episode file (format v2, phase4_design §4 / `EPISODE_HEADER_KEYS`): who played, the exact
    simulator, where the window lies on the real tile, timing, weather, fleet and places. Plus the v1
    keys `map_id` and `config` (scenario, fleet, slots, bases) that older readers and the phase-0 tools use."""
    from src.experiments import git_commit

    sc, window = env.scenario, env.window
    meta = window.meta
    origin_utm = None
    if "transform" in meta:  # top-left corner of the window on the tile (before any rotation / flip)
        a, _, x0, _, e, y0 = meta["transform"][:6]
        origin_utm = [round(x0 + sc.window_origin[1] * a, 1), round(y0 + sc.window_origin[0] * e, 1)]
    named = env.places.get("dip_sites", [])

    def dip(x: float, y: float) -> dict:
        hit = next((d for d in named if abs(d["x"] - x) < 1.0 and abs(d["y"] - y) < 1.0), None)
        out = {"x": round(float(x), 1), "y": round(float(y), 1)}
        return dict(out, name=hit["name"], kind=hit["kind"]) if hit else out

    def point(xy: tuple[float, float]) -> dict:
        return {"x": round(float(xy[0]), 1), "y": round(float(xy[1]), 1)}

    base = env.places.get("helibase")
    slots = [{"id": u.uid, "type": UNIT_TYPE_NAMES[u.unit_type], "slot": u.slot} for u in env.units]
    return {
        "run_id": None,  # set by save_recording
        "map_id": window.tile_id,
        "policy": env.policy_name,
        "seed": env.episode_seed,
        "sim_version": env.cfg["sim"]["sim_version"],
        "config_hash": config_hash(env.cfg),
        "git_commit": git_commit(),
        "map": {
            "map_id": window.tile_id,
            "tile_id": sc.tile_id,
            "split": meta.get("split"),
            "window_cells": env.n_cells,
            "cell_m": CELL_SIZE_M,
            "tile_cells": meta.get("cells"),
            "window_origin_rc": list(sc.window_origin),
            "crs": meta.get("crs"),
            "origin_utm_m": origin_utm,
            "k_rot90": sc.k_rot90,
            "flip": sc.flip,
        },
        "start_hour": sc.start_hour,
        "frame_min": 1,
        "decision_every_min": DECISION_EVERY_MIN,
        "max_min": EPISODE_MAX_MIN,
        "weather": {
            "wind_mps": sc.wind_speed_mps,
            "wind_from_deg": sc.wind_from_deg,
            "moisture": sc.moisture,
            "wind_shift": sc.wind_shift,
        },
        "fleet": slots,
        "places": {
            "helibases": [dict(point(env.heli_base), name=base["name"]) if base else point(env.heli_base)],
            "dip_sites": [dip(x, y) for x, y in env.dip_sites],
            "water_points": [point(xy) for xy in env.water_points],
            "stations": [point(env.station)],
            "staging": point(env.staging),
        },
        "statuses": list(UNIT_STATUS_NAMES),
        "config": {
            "sim_version": env.cfg["sim"]["sim_version"],
            "config_hash": config_hash(env.cfg),
            "scenario": sc.to_dict(),
            "fleet": dict(env.episode_fleet),
            "slots": slots,
            # v1: drones are masked; the viewer hides them instead of drawing idle drones (VIEWER_BRIEF V7).
            "drones_enabled": bool(env.cfg["units"]["drone"]["enabled"]),
            # Where units wait before the alarm (metres in the window frame, may be off-map).
            "bases": {
                "helibase": list(env.heli_base),
                "station": list(env.station),
                "staging": list(env.staging),
            },
        },
    }


def map_file(env) -> dict:
    """The window's map file for the viewer, from the simulator's own data (D123): static layers, every dip site and
    water point the units can use (no cut: the off-map sea/reservoirs come after the window's own water cells, so a
    cut could hide them), the real places' names, the flaming minutes of every cell (the fire engine's own burn
    time, layer `flaming_min`: the viewer's flame / smoulder split is the simulation's) and the road lines the trucks
    drive on (`roads`, the same polylines as `env.road_pieces`)."""
    extra = {"staging": list(env.staging), "heli_base": list(env.heli_base),
             "dip_sites": env.dip_sites.round(1).tolist(), "water_points": env.water_points.round(1).tolist(),
             "places": env.places}  # fmt: skip
    data = map_to_json(env.window, env.window.tile_id, extra)
    data["layers"]["flaming_min"] = np.round(env.burn_minutes, 1).ravel().tolist()
    if env.road_pieces:
        data["roads"] = env.road_pieces
        data["meta"]["roads_source"] = (env.window.road_ways or {}).get("source", "OpenStreetMap")
    return data


def save_recording(env, out_dir: Path, run_id: str) -> tuple[Path, Path]:
    """Write runs/<run_id>.json.gz and maps/<map_id>.json for the viewer (env must have been made with record=True)."""
    map_path = out_dir / "maps" / f"{env.window.tile_id}.json"
    map_path.parent.mkdir(parents=True, exist_ok=True)
    map_path.write_text(json.dumps(map_file(env), separators=(",", ":")), encoding="utf-8")
    env.recorder.header["run_id"] = run_id
    if (
        env.recorder.ending is None
    ):  # the script stopped before the episode ended (e.g. a 2 h direction check)
        env.recorder.finish(episode_ending(env, truncated=False, stopped=True))
    run_path = env.recorder.save(out_dir / "runs" / f"{run_id}.json.gz")
    return map_path, run_path
