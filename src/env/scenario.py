"""Per-episode scenario sampling (PROJECT.md §5.7).

An episode = one tile (training split only, unless evaluating), one window of W × W cells (contract v2:
W = scenario.window.cells, v1: 128) centred on the (first) ignition, map variation, wind, moisture, start hour, alarm delay, unit bases
and dip-site distance. Everything comes from the episode's Generator, so a seed reproduces it.
The frozen test / validation sets (configs/test_set.yaml, configs/val_set.yaml) store EXPLICIT scenarios,
so changes to this sampler can never silently change them.

Bases, no patrol (team decision 2026-10-14): helicopters wait at an off-map helibase 8–25 km away;
crews wait at a Civil Defense station = the village (≥ station_min_cells built-up cells) of the tile
nearest to the ignition. Nobody moves before the alarm (10–20 min after ignition); then each unit needs
its turnout time and the real trip from its base.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from pathlib import Path

import numpy as np
from scipy import ndimage
from scipy.ndimage import distance_transform_edt

from src.contract import CELL_SIZE_M, UNIT_TYPE_NAMES, WINDOW_CELLS_V1
from src.env.fleet import parse_fleet, sample_fleet
from src.mapprep.roads import attach_roads
from src.mapprep.synthetic import BUILT, landcover_to_layers, procedural_map
from src.mapprep.tilemap import TileMap
from src.mapprep.variation import rotate_bearing, transform_point, vary

MAPS_DIR = Path(__file__).resolve().parents[2] / "data" / "maps"
# Scenario sets v1 (test-set-v1) were made on 256² tiles with 128² windows. A spec without its own `tile_cells` /
# `window_cells` fields is replayed on a bigger tile / window by shifting its coordinates (scenario_from_spec).
SET_V1_TILE_CELLS = 256


@dataclass
class Scenario:
    tile_id: str
    window_origin: tuple[int, int]  # top-left (row, col) of the window in the tile
    ignitions: list[tuple[int, int]]  # (row, col) in the final (varied) window
    wind_speed_mps: float
    wind_from_deg: float  # meteorological "from" direction, already rotated with the map
    moisture: str  # very_dry | dry | moderate
    start_hour: float
    alarm_delay_min: float  # ignition → alarm; nobody moves before this
    dip_distance_km: float
    k_rot90: int = 0
    flip: bool = False
    variation_seed: int = 0
    hot_dry_wind: bool = False
    wind_shift: dict | None = None  # {"t_min": int, "new_from_deg": float, optional "new_speed_mps": float}
    helibase: dict = field(default_factory=dict)  # {"dist_km", "bearing_deg"} from the window centre
    station_xy: tuple[float, float] | None = None  # Civil Defense station, metres in the (varied) window
    turnout_min: list[float] = field(default_factory=list)  # per PRESENT unit in slot order, after the alarm
    ignition_times: list[int] = field(default_factory=list)  # minute each ignition starts (default all 0)
    extras: dict = field(default_factory=dict)
    fleet: dict | None = None  # {type name: count} (src/env/fleet.py); None = units.fleet (old recordings)

    def to_dict(self) -> dict:
        return asdict(self)


def sample_start_hour(rng: np.random.Generator, hour_cfg: dict) -> float:
    """Training start hour: with probability `day_prob` uniform in `day_hours`, else uniform in the other hours.

    Why weighted (team 2026-10-15): helicopters are grounded at night, so uniform 0–24 h starts gave ~half the
    training episodes without air support. The frozen test/val sets keep their own explicit hours.
    """
    lo, hi = hour_cfg["day_hours"]
    if rng.random() < hour_cfg["day_prob"]:
        hour = rng.uniform(lo, hi)
    else:
        hour = rng.uniform(hi, lo + 24.0) % 24.0  # the night/evening part, wrapping past midnight
    return round(float(hour), 2)


class WindWalk:
    """Slow random wind changes around the scenario's wind (SIM-V2 decision S9, 2026-10-18).

    Real wind wanders: its direction swings by tens of degrees and its speed by ~15 % over an hour, then comes back.
    Model: one Ornstein–Uhlenbeck process for the direction offset (degrees) and one for the relative speed offset,
    updated every `update_min` minutes with the exact AR(1) step

        x ← ρ·x + σ·√(1 − ρ²)·ε,    ρ = exp(−update_min / tau_min),    ε ~ N(0, 1)

    so the offsets start at 0, stay centred on 0 (the wind's MEAN stays the sampled wind) and have standard deviation
    σ in the long run; tau_min is how long a gust of direction lasts. The env adds the offsets to the current mean
    wind (the sampled one, or the new one after a scheduled wind shift). The walk has its own generator, seeded from
    the episode seed, so the same seed gives the same wind and no other random draw of the episode moves.
    """

    def __init__(self, walk_cfg: dict, episode_seed: int):
        self.cfg = walk_cfg
        self.rng = np.random.default_rng([int(episode_seed), 9])  # 9: the S9 stream, separate from the env's
        self.rho = float(np.exp(-walk_cfg["update_min"] / walk_cfg["tau_min"]))
        self.dir_offset_deg = 0.0
        self.speed_offset = 0.0  # fraction of the mean speed

    def advance(self) -> None:
        """One update step (called every `update_min` sim-minutes)."""
        shrink, kick = self.rho, np.sqrt(1.0 - self.rho**2)
        e_dir, e_speed = self.rng.standard_normal(2)
        self.dir_offset_deg = shrink * self.dir_offset_deg + kick * self.cfg["dir_sigma_deg"] * e_dir
        self.speed_offset = shrink * self.speed_offset + kick * self.cfg["speed_sigma_frac"] * e_speed

    def apply(self, mean_speed: float, mean_from_deg: float, ahead_min: float = 0.0) -> tuple[float, float]:
        """(speed m/s, from-direction °) = mean wind + offsets; with `ahead_min` > 0, the EXPECTED wind that many
        minutes ahead (the offsets decay by exp(−ahead/tau) on average — what the 1-h forecast uses)."""
        decay = float(np.exp(-ahead_min / self.cfg["tau_min"]))
        speed = max(mean_speed * (1.0 + decay * self.speed_offset), 0.0)
        return float(speed), float((mean_from_deg + decay * self.dir_offset_deg) % 360.0)


def load_tiles(split: str, cfg: dict, source: str = "auto") -> list[TileMap]:
    """Tiles of one split from data/maps/. `source="synthetic"` (or no built tiles) → procedural tiles."""
    tiles: list[TileMap] = []
    if source in ("auto", "tiles") and MAPS_DIR.exists():
        for directory in sorted(MAPS_DIR.iterdir()):
            if (directory / "meta.json").exists():
                tile = TileMap.load(directory)
                if tile_split(tile, cfg) == split:
                    attach_roads(tile)  # OSM road layer when data/roads has a frame-checked cache (D101)
                    tiles.append(tile)
    if source == "tiles" and not tiles:
        raise FileNotFoundError(f"no built '{split}' tiles in {MAPS_DIR}; run src.mapprep.build_tile")
    if not tiles:
        fuel_keys = list(cfg["fire"]["fuel_models"])
        offset = 0 if split == "train" else 10_000  # different procedural worlds for test
        tiles = [procedural_map(cfg["tiles"]["tile_cells"], offset + s, cfg, fuel_keys) for s in range(4)]
        for tile in tiles:
            tile.meta["split"] = split
    for tile in tiles:
        refresh_fuel(tile, cfg)
    return tiles


def tile_split(tile: TileMap, cfg: dict) -> str:
    """train | val | test. The CONFIG is authoritative (configs/tiles.yaml, then configs/tile_bank.yaml),
    not the meta.json written at build time — so moving a region to val/test can't be undone by a stale file."""
    named = cfg["tiles"]["tiles"].get(tile.tile_id)
    if named is not None:
        return named["split"]
    bank = cfg.get("tile_bank") or {}
    if tile.tile_id in (bank.get("tiles") or {}):
        return "train"
    return tile.meta.get("split", "train")


def refresh_fuel(tile: TileMap, cfg: dict) -> None:
    """Re-derive the fuel layer from land cover with the CURRENT configs.

    Why: a tile stores fuel as an index into the fuel-model list of configs/fire.yaml at build time.
    Adding a model (e.g. FM8) or remapping a class (villages FM9 → FM8) would silently shift those
    indices. Land cover is the raw data, so the fuel is always rebuilt from it at load time.
    """
    fuel_keys = list(cfg["fire"]["fuel_models"])
    tile.fuel = landcover_to_layers(tile.landcover, cfg["tiles"], fuel_keys)["fuel"]
    tile.fuel_keys = fuel_keys


def _ignition_weights(tile: TileMap, scen_cfg: dict) -> np.ndarray:
    """Where fires start: burnable cells, weighted by fire history and boosted near villages/farms."""
    ign = scen_cfg["ignition"]
    weights = tile.burnable.astype(np.float64)
    if ign["use_fire_history"]:
        weights *= tile.fire_history
    high_value = tile.value >= 20.0  # villages, cedars, farms
    if high_value.any():
        dist_m = distance_transform_edt(~high_value) * 30.0
        weights *= np.where(dist_m <= ign["near_value_radius_m"], ign["near_value_boost"], 1.0)
    weights[tile.value >= 20.0] *= 0.25  # start next to, not inside, the asset
    return weights


def scenario_from_spec(spec: dict, cfg: dict) -> tuple[Scenario, TileMap]:
    """Build the exact Scenario + window of one entry of configs/test_set.yaml / val_set.yaml.

    Nothing is sampled here: every number comes from the file, so later changes to the sampler can never
    silently change a frozen set. Variation is always "none" for evaluation sets.
    """
    tile = TileMap.load(MAPS_DIR / spec["tile"])
    refresh_fuel(tile, cfg)
    attach_roads(tile)
    # Same world, bigger frame (SIM-V2 Phase 2, D73): a v1 spec is centred in the same place of the real map; a tile
    # built larger around the same centre shifts tile coordinates by dt, a larger window shifts window coordinates
    # (ignitions, station) by dw. With a 256² tile and a 128² window both shifts are 0 = the v1 replay.
    n = int(cfg["scenario"]["window"]["cells"])
    dt = (tile.shape[0] - int(spec.get("tile_cells", SET_V1_TILE_CELLS))) // 2
    dw = (n - int(spec.get("window_cells", WINDOW_CELLS_V1))) // 2
    half = n // 2
    wr, wc = spec["window_center"][0] + dt, spec["window_center"][1] + dt
    window = tile.crop(wr - half, wc - half, n, suffix="")
    window.tile_id = f"{spec['tile']}_{spec['id']}"
    window.meta["split"] = tile_split(tile, cfg)
    shift = spec.get("wind_shift")
    scenario = Scenario(
        tile_id=spec["tile"],
        window_origin=(wr - half, wc - half),
        ignitions=[(int(r) + dw, int(c) + dw) for r, c, _ in spec["ignitions"]],
        ignition_times=[int(t) for _, _, t in spec["ignitions"]],
        wind_speed_mps=float(spec["wind"]["speed"]),
        wind_from_deg=float(spec["wind"]["dir_deg"]),
        moisture=spec["moisture"],
        start_hour=float(spec["start_hour"]),
        alarm_delay_min=float(spec["alarm_delay_min"]),
        dip_distance_km=float(spec["dip_distance_km"]),
        wind_shift=None if shift is None else {
            "t_min": int(shift["t_min"]), "new_from_deg": float(shift["dir_deg"]),
            "new_speed_mps": float(shift["speed"]),
        },
        helibase=dict(spec["helibase"]),
        station_xy=tuple(float(v) + dw * CELL_SIZE_M for v in spec["station"]),
        turnout_min=[float(v) for v in spec["turnout_min"]],
        extras={"set_id": spec["id"], "sim_seed": int(spec["sim_seed"])},
        fleet=parse_fleet(spec["fleet"]) if "fleet" in spec else None,
    )  # fmt: skip
    return scenario, window


def scenario_from_record(rec: dict, cfg: dict) -> tuple[Scenario, TileMap]:
    """Rebuild a RECORDED episode's Scenario + window from its header (episode file `header.config.scenario`).

    Nothing is re-sampled, so a recording replays even after the sampler or the tile size changed: the window is cut
    at the recorded origin (shifted by dt if the tile was rebuilt larger around the same centre, D73) and varied
    with the recorded variation seed. The window size must be the recorded one (v1 recordings: 128).
    """
    n = int(cfg["scenario"]["window"]["cells"])
    if n != int(rec.get("window_cells", WINDOW_CELLS_V1)):
        raise ValueError(
            f"recording has a {rec.get('window_cells', WINDOW_CELLS_V1)}-cell window, config says {n}"
        )
    tile = TileMap.load(MAPS_DIR / rec["tile_id"])
    attach_roads(tile)
    refresh_fuel(tile, cfg)
    dt = (tile.shape[0] - int(rec.get("tile_cells", SET_V1_TILE_CELLS))) // 2
    origin = (int(rec["window_origin"][0]) + dt, int(rec["window_origin"][1]) + dt)
    window = tile.crop(origin[0], origin[1], n, suffix="")
    if cfg["scenario"]["variation"]["enabled"]:  # same draws as sample_scenario step 2
        window, _, _ = vary(
            window, cfg["scenario"]["variation"], np.random.default_rng(int(rec["variation_seed"]))
        )
    fields = dict(rec, window_origin=origin, ignitions=[tuple(int(v) for v in rc) for rc in rec["ignitions"]])
    if fields.get("station_xy") is not None:
        fields["station_xy"] = tuple(fields["station_xy"])
    return Scenario(**fields), window


def turnout_draws(fleet: dict[str, int], cfg: dict, rng: np.random.Generator) -> list[float]:
    """Turnout minutes of every present unit, in slot order (heli: helicopter range; hand crew: its own range;
    engine and drone: the engine crew's range, as in v1). With the v1 fleet these are exactly the v1 draws."""
    ranges = {"heli": cfg["units"]["helicopter"], "handcrew": cfg["units"]["handcrew"]}
    out = []
    for name in UNIT_TYPE_NAMES:
        lo, hi = ranges.get(name, cfg["units"]["crew"])["turnout_min"]
        out += [float(rng.integers(lo, hi + 1)) for _ in range(fleet[name])]
    return out


def _station_cell(tile: TileMap, ignition_rc: tuple[int, int], min_cells: int) -> tuple[int, int] | None:
    """(row, col) in TILE cells of the Civil Defense station: the centre of the built-up cluster
    (≥ min_cells cells) nearest to the ignition, snapped to a built-up cell. None if there is none."""
    labels, n = ndimage.label(tile.landcover == BUILT)
    if n == 0:
        return None
    sizes = ndimage.sum(np.ones_like(labels), labels, range(1, n + 1))
    big = [i + 1 for i, size in enumerate(sizes) if size >= min_cells]
    if not big:
        return None
    centres = np.array(ndimage.center_of_mass(tile.landcover == BUILT, labels, big))
    d2 = (centres[:, 0] - ignition_rc[0]) ** 2 + (centres[:, 1] - ignition_rc[1]) ** 2
    best = int(np.argmin(d2))
    cells = np.argwhere(labels == big[best])  # snap the centre to the nearest cell of that village
    cr, cc = centres[best]
    r, c = cells[int(np.argmin((cells[:, 0] - cr) ** 2 + (cells[:, 1] - cc) ** 2))]
    return int(r), int(c)


def _sample_wind(rng: np.random.Generator, wind_cfg: dict) -> tuple[float, float, bool]:
    """(speed m/s, from-direction degrees, hot-dry flag) from the climatology mixture."""
    hot = wind_cfg["hot_dry_wind"]
    if rng.random() < hot["prob"]:
        return (
            float(rng.uniform(*hot["speed_mps"])),
            float(rng.normal(hot["mean_deg"], hot["std_deg"]) % 360),
            True,
        )
    comps = wind_cfg["directions"]
    probs = np.array([c["weight"] for c in comps], dtype=float)
    comp = comps[rng.choice(len(comps), p=probs / probs.sum())]
    return (
        float(rng.uniform(*wind_cfg["speed_mps"])),
        float(rng.normal(comp["mean_deg"], comp["std_deg"]) % 360),
        False,
    )


def add_fires_argument(parser) -> None:
    """The shared --fires option of the episode scripts (D121)."""
    parser.add_argument(
        "--fires",
        type=int,
        default=None,
        help="number of fires in every sampled episode (default: configs/scenario.yaml ignition.n_fires, "
        "i.e. 1 plus the sampled second fire); extra fires start ignition.extra_fire_delay_min after the first",
    )


def sample_scenario(
    rng: np.random.Generator, cfg: dict, tiles: list[TileMap], n_fires: int | None = None
) -> tuple[Scenario, TileMap]:
    """Draw a scenario and build its W × W window (varied if enabled). Returns (scenario, window).

    `n_fires` (D121) asks for exactly that many fires (None = the config: `ignition.n_fires`, plus the sampled
    second fire when that is 1). Fewer are placed if the window has no room left at the minimum separation."""
    scen_cfg = cfg["scenario"]
    if n_fires is not None and n_fires < 1:
        raise ValueError(f"n_fires must be >= 1, got {n_fires}")
    tile = tiles[int(rng.integers(len(tiles)))]
    h, w = tile.shape
    n = int(scen_cfg["window"]["cells"])
    half = n // 2

    # 1) First ignition, far enough from the tile edge for a centred window.
    weights = _ignition_weights(tile, scen_cfg)
    inner = np.zeros_like(weights)
    inner[half : h - half + 1, half : w - half + 1] = weights[half : h - half + 1, half : w - half + 1]
    flat = inner.ravel() / inner.sum()
    r, c = np.unravel_index(int(rng.choice(flat.size, p=flat)), inner.shape)
    origin = (int(r) - half, int(c) - half)
    window = tile.crop(origin[0], origin[1], n, suffix="")
    station_rc = _station_cell(tile, (int(r), int(c)), cfg["units"]["crew"]["station_min_cells"])

    # 2) Map variation (training only). Track the ignition through rot90/flip with a marker array.
    marker = np.zeros((n, n), dtype=bool)
    marker[half, half] = True
    k_rot90, flip, var_seed = 0, False, int(rng.integers(2**31))
    if scen_cfg["variation"]["enabled"] and tile.meta.get("split") != "test":
        window, k_rot90, flip = vary(window, scen_cfg["variation"], np.random.default_rng(var_seed))
        marker = np.rot90(marker, k_rot90)
        marker = np.fliplr(marker) if flip else marker
    ignitions = [tuple(int(v) for v in np.argwhere(marker)[0])]

    # 3) Extra simultaneous fires (W4: 2, W5: up to 3), far enough apart.
    ign_cfg = scen_cfg["ignition"]
    extra_w = _ignition_weights(window, scen_cfg)
    # Phase 1b (2026-10-21): training mirrors the frozen sets' mix (second fire, wind shift). Those draws use their
    # OWN generator, derived from the variation seed already drawn above, so every other draw of `rng` (and thus
    # every scenario sampled before this change, e.g. the Phase 0 recording) stays exactly the same.
    mix_rng = np.random.default_rng([var_seed, 5])
    cfg_fires = int(ign_cfg["n_fires"])
    # Drawn exactly as before D121 (only when the config says 1 fire), so the mix stream never moves.
    sampled_second = cfg_fires == 1 and mix_rng.random() < ign_cfg.get("second_fire_prob", 0.0)
    if n_fires is None:
        explicit = cfg_fires > 1
        n_extra = cfg_fires - 1 if explicit else int(sampled_second)
    else:
        explicit, n_extra = True, n_fires - 1
    # D121: fires asked for on purpose are placed with their OWN generator, so a seed keeps its weather, hour and
    # fleet whatever the number of fires (the same scenario with 1, 2 or 3 fires can be compared).
    fires_rng = np.random.default_rng([var_seed, 6])
    delays = [int(d) for d in ign_cfg.get("extra_fire_delay_min", [0])]
    ignition_times = [0]
    for _ in range(n_extra):
        rows, cols = np.mgrid[0:n, 0:n]
        for ir, ic in ignitions:
            extra_w[np.maximum(abs(rows - ir), abs(cols - ic)) < ign_cfg["min_separation_cells"]] = 0.0
        # not next to the window border, or it would count as escaped at once (contract v2)
        margin = ign_cfg["border_margin_cells"]
        extra_w[np.minimum.reduce([rows, cols, n - 1 - rows, n - 1 - cols]) < margin] = 0.0
        if extra_w.sum() <= 0:
            break
        p = extra_w.ravel() / extra_w.sum()
        if explicit:  # several fires on purpose (config n_fires > 1, --fires, reset option)
            pick = int(fires_rng.choice(p.size, p=p))
            ignition_times.append(delays[0] if len(delays) == 1 else int(fires_rng.choice(delays)))
        else:  # the sampled second fire: own generator, starts 0 / 10 / 20 min later like the frozen sets
            pick = int(mix_rng.choice(p.size, p=p))
            ignition_times.append(int(mix_rng.choice(ign_cfg["second_fire_delay_min"])))
        ignitions.append(tuple(int(v) for v in np.unravel_index(pick, extra_w.shape)))

    # 4) Weather, time, logistics.
    wind_speed, wind_from, hot = _sample_wind(rng, scen_cfg["wind"])
    wind_from = rotate_bearing(wind_from, k_rot90, flip)  # the wind turns with the map
    if hot:
        moisture = scen_cfg["wind"]["hot_dry_wind"]["moisture"]
    else:
        names = list(scen_cfg["moisture"]["probs"])
        probs = np.array([scen_cfg["moisture"]["probs"][n] for n in names], dtype=float)
        moisture = names[int(rng.choice(len(names), p=probs / probs.sum()))]
    shift_cfg = scen_cfg["wind"]["shift"]
    wind_shift = None
    if shift_cfg["enabled"] and mix_rng.random() < shift_cfg.get("prob", 1.0):
        # Same recipe as the frozen sets (scripts/make_scenario_set.py): new direction ± 45–135°, new speed
        # = old + N(0, speed_sigma), clipped to the sampled speed range. Own generator (see step 3).
        delta = mix_rng.uniform(*shift_cfg["delta_deg"]) * mix_rng.choice([-1, 1])
        lo_speed, hi_speed = scen_cfg["wind"]["speed_mps"]
        wind_shift = {
            "t_min": int(mix_rng.integers(*shift_cfg["time_min"])),
            "new_from_deg": float((wind_from + delta) % 360),
            "new_speed_mps": float(
                np.clip(wind_speed + mix_rng.normal(0, shift_cfg["speed_sigma_mps"]), lo_speed, hi_speed)
            ),
        }

    # 5) Bases. Station: tile cell → window metres → same rot/flip as the map. Helibase: off-map.
    size_m = n * CELL_SIZE_M
    if station_rc is not None:
        sx = (station_rc[1] - origin[1] + 0.5) * CELL_SIZE_M
        sy = (station_rc[0] - origin[0] + 0.5) * CELL_SIZE_M
        station_xy = transform_point(sx, sy, k_rot90, flip, size_m)
    else:  # no village big enough in the tile: an off-map station at a random bearing
        bearing = np.radians(rng.uniform(0, 360))
        far = cfg["units"]["crew"]["offmap_station_km"] * 1000.0
        ix, iy = (ignitions[0][1] + 0.5) * CELL_SIZE_M, (ignitions[0][0] + 0.5) * CELL_SIZE_M
        station_xy = (ix + far * np.sin(bearing), iy - far * np.cos(bearing))
    heli_cfg = cfg["units"]["helicopter"]
    helibase = {
        "dist_km": round(float(rng.uniform(*heli_cfg["base_distance_km"])), 2),
        "bearing_deg": round(float(rng.uniform(0, 360)), 1),
    }
    # Fleet (Phase 4c): a sampled fleet and its turnout times come from their own streams, so the scenario's other
    # draws (hour, alarm, ...) do not depend on the fleet size; the fixed fleet keeps the v1 draws exactly.
    sampler = scen_cfg["fleet_sampler"]
    if sampler["enabled"]:
        fleet = sample_fleet(sampler, np.random.default_rng([var_seed, 11]))
        turnout = turnout_draws(fleet, cfg, np.random.default_rng([var_seed, 12]))
    else:
        fleet = parse_fleet(cfg["units"]["fleet"])
        turnout = turnout_draws(fleet, cfg, rng)

    scenario = Scenario(
        tile_id=tile.tile_id,
        window_origin=origin,
        ignitions=ignitions,
        ignition_times=ignition_times,
        wind_speed_mps=round(wind_speed, 2),
        wind_from_deg=round(wind_from, 1),
        moisture=moisture,
        start_hour=sample_start_hour(rng, scen_cfg["start_hour"]),
        alarm_delay_min=float(
            rng.integers(scen_cfg["alarm_delay_min"][0], scen_cfg["alarm_delay_min"][1] + 1)
        ),
        dip_distance_km=round(float(rng.uniform(*scen_cfg["dip_site_distance_km"])), 2),
        k_rot90=k_rot90,
        flip=flip,
        variation_seed=var_seed,
        hot_dry_wind=hot,
        wind_shift=wind_shift,
        helibase=helibase,
        station_xy=(round(float(station_xy[0]), 1), round(float(station_xy[1]), 1)),
        turnout_min=turnout,
        fleet=fleet,
    )
    window.tile_id = f"{tile.tile_id}_r{origin[0]}c{origin[1]}k{k_rot90}{'f' if flip else ''}"
    return scenario, window
