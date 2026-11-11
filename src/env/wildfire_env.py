"""WildfireEnv — the Gymnasium environment the commander trains in (PROJECT.md §5).

One `step(action)` = one decision = 5 physics minutes:

    orders → for each minute: units.tick → fire.step → crews caught? → metrics → frame
           → threat map → reward → observation → masks

Observation: Dict(grid=float32[14,W/2,W/2], vec=float32[13 + 12·13]) — contract v2: the fire and units run on a
W × W window of 30 m cells (W = scenario.window.cells: 128 or 192), pooled 2 × 2 for the agent (src/env/observation.py).
Action: MultiDiscrete([64, n_modes] per slot) over the 13 fixed slots heli ×3 · engine ×4 · hand crew ×3 · drone ×3
(D100); the episode's fleet (src/env/fleet.py) fills some of them, the absent slots are masked to sector 0 + one
no-op mode and never act. Masks for MaskablePPO via `action_masks()`.
Info: burned_ha, value_lost, water_used_L, flight_min, crew_min, fire_out, escaped, units (+ reward_terms).
Ends: terminated when no cell burns (fire out) or when a window-border cell burns (ESCAPED, contract v2:
initial attack failed, escape penalty); truncated at 6 h.

Example:
    env = WildfireEnv()                       # real tiles if built, else procedural ones
    obs, info = env.reset(seed=0)
    obs, r, terminated, truncated, info = env.step(env.action_space.sample(mask=...))
"""

from __future__ import annotations

import dataclasses
import json
from pathlib import Path

import gymnasium as gym
import numpy as np
from gymnasium import spaces

from src.config import config_hash, load_config
from src.contract import (
    ACTION_NVEC,
    CELL_AREA_HA,
    CELL_SIZE_M,
    DECISION_EVERY_MIN,
    EPISODE_MAX_MIN,
    FLEET_LAYOUT,
    MODES,
    N_CHANNELS,
    N_SECTORS,
    N_SLOTS,
    NO_OP_MODE,
    UNIT_STATUS_NAMES,
    UNIT_TYPE_NAMES,
    CellState,
    DroneMode,
    HeliMode,
    UnitType,
    fleet_slots,
    obs_cells,
    vec_size,
)
from src.env.fleet import fleet_label, fleet_types, parse_fleet
from src.env.observation import Pooler, build_grid, build_vec, obs_mode_is_drone, static_channels
from src.env.recorder import EpisodeRecorder
from src.env.reward import decision_reward
from src.env.scenario import (
    Scenario,
    WindWalk,
    load_tiles,
    sample_scenario,
    scenario_from_spec,
    turnout_draws,
)
from src.env.threat import THREAT_HORIZON_MIN, threat_map
from src.fire.moisture import class_at, class_index, in_hours
from src.fire.ros_field import RosTable, directional_ros
from src.fire.spread import FireGrid
from src.fire.terrain import slope_and_upslope
from src.mapprep.places import dippable_cells, georeferenced, nearest_place, offmap_dip_sites, roadside_cell
from src.mapprep.roads import window_roads
from src.mapprep.tilemap import TileMap
from src.units.base import Unit, WorldContext, cell_center, offset_point
from src.units.crew import Crew
from src.units.drone import Drone
from src.units.engine import Engine
from src.units.handcrew import HandCrew
from src.units.helicopter import Helicopter
from src.units.pathing import GroundRouter
from src.units.roadgraph import RoadGraph


class WildfireEnv(gym.Env):
    metadata = {"render_modes": ["rgb_array"], "render_fps": 4}

    def __init__(
        self,
        config_overrides: dict | None = None,
        map_source: str = "auto",
        split: str = "train",
        record: bool = False,
        policy_name: str = "unknown",
        render_mode: str | None = None,
        seed: int | None = None,
        fleet=None,
    ):
        """
        map_source: "auto" (built tiles, else procedural) · "tiles" (built tiles only) · "synthetic"
        split: "train" or "test" — the held-out tiles are only ever used with split="test"
        record: keep an EpisodeRecorder (env.recorder) for the 2.5D viewer
        fleet: hand-picked fleet for every episode ("3,4,3,3" or {type: n}); overrides sets and the sampler
        """
        super().__init__()
        self.cfg = load_config(config_overrides)
        self.split = split
        self.record = record
        self.policy_name = policy_name
        self.render_mode = render_mode
        self.fleet = list(FLEET_LAYOUT)  # the type of every slot (fixed, contract v2 / D100)
        self.nvec = list(ACTION_NVEC)
        fleet = fleet if fleet is not None else self.cfg["units"].get("fleet_override")
        self.fleet_override = parse_fleet(fleet) if fleet is not None else None
        self.table = RosTable(self.cfg["fire"])
        self.tiles = load_tiles(split, self.cfg, map_source)
        # Contract v2: physics window W × W cells (config, chosen by measurement), 8 × 8 sectors of W / 8 cells.
        self.n_cells = int(self.cfg["scenario"]["window"]["cells"])
        n_obs = obs_cells(self.n_cells)  # agent grid W/2; raises if W is not a multiple of 16
        self.size_m = self.n_cells * CELL_SIZE_M
        self.pooler = Pooler(self.n_cells)
        self.observation_space = spaces.Dict(
            {
                "grid": spaces.Box(0.0, 1.0, (N_CHANNELS, n_obs, n_obs), dtype=np.float32),
                "vec": spaces.Box(-5.0, 5.0, (vec_size(N_SLOTS),), dtype=np.float32),
            }
        )
        self.action_space = spaces.MultiDiscrete(self.nvec)
        self.recorder: EpisodeRecorder | None = None
        self._seed = seed
        if seed is not None:
            self.reset(seed=seed)

    # ================================================================ reset
    def reset(self, *, seed: int | None = None, options: dict | None = None):
        super().reset(seed=seed)
        options = options or {}
        self.episode_seed = seed if seed is not None else int(self.np_random.integers(2**31))
        if "spec" in options:  # one explicit entry of configs/test_set.yaml / val_set.yaml
            self.scenario, self.window = scenario_from_spec(options["spec"], self.cfg)
            if self.window.meta["split"] != self.split:  # a train env can never open a test/val tile
                raise ValueError(
                    f"scenario tile {self.scenario.tile_id!r} is split {self.window.meta['split']!r}, "
                    f"env split is {self.split!r}"
                )
        elif "scenario" in options:  # a fixed scenario object; options["tile_id"] restricts the tile
            self.scenario, self.window = options["scenario"], options["window"]
        else:
            tiles = (
                [t for t in self.tiles if t.tile_id == options["tile_id"]]
                if "tile_id" in options
                else self.tiles
            )
            if not tiles:
                raise ValueError(f"tile {options['tile_id']!r} is not in the '{self.split}' split")
            # options["true_north"] (D158): no rot90 / mirror, for the viewer's demo and live episodes
            self.scenario, self.window = sample_scenario(
                self.np_random, self.cfg, tiles, bool(options.get("true_north", False))
            )
        if "start_hour" in options:
            self.scenario = self._with_start_hour(self.scenario, options)
        self._setup_world(self.window, self.scenario)
        return self._observation(), self._info({})

    @staticmethod
    def _with_start_hour(sc: Scenario, options: dict) -> Scenario:
        """The same scenario with a fixed local start hour (D126), e.g. a daytime demo episode.

        Applied after sampling, so the seed still picks the same tile, fire and wind (only the clock changes:
        daylight, night grounding, the moisture cycle). Frozen test/val entries keep their own hours.
        """
        if "spec" in options:
            raise ValueError("start_hour cannot override a frozen test/val scenario (it stores its own hour)")
        hour = float(options["start_hour"])
        if not 0.0 <= hour < 24.0:
            raise ValueError(f"start_hour must be in [0, 24), got {hour}")
        return dataclasses.replace(sc, start_hour=hour)

    def _setup_world(self, window: TileMap, sc: Scenario) -> None:
        fire_cfg, units_cfg = self.cfg["fire"], self.cfg["units"]
        rng = self.np_random
        if window.shape != (self.n_cells, self.n_cells):
            raise ValueError(f"window {window.shape} does not match scenario.window.cells = {self.n_cells}")
        self.t = 0
        self.wind_speed, self.wind_from = sc.wind_speed_mps, sc.wind_from_deg
        # S9: the MEAN wind (sampled, or the new one after a scheduled shift) + a slow random walk around it.
        self.mean_wind_speed, self.mean_wind_from = sc.wind_speed_mps, sc.wind_from_deg
        walk_cfg = self.cfg["scenario"]["wind"]["walk"]
        self.wind_walk = WindWalk(walk_cfg, self.episode_seed) if walk_cfg["enabled"] else None
        self.base_moisture = class_index(sc.moisture, fire_cfg)
        self.tan_slope, self.upslope = slope_and_upslope(window.elevation, CELL_SIZE_M)
        categories = np.array(self.table.categories + [""])  # index −1 → "" (non-fuel)
        self.fuel_category = categories[window.fuel]
        burn_minutes = np.where(window.fuel >= 0, self.table.burn_minutes[np.maximum(window.fuel, 0)], 0.0)
        self.burn_minutes = burn_minutes  # flaming minutes per cell; the viewer reads them from the map file
        spot_source = np.isin(self.fuel_category, fire_cfg["spotting"]["source_categories"])
        # D4: effective litres that put out a burning cell, by fuel category (configs/fire.yaml wet.extinguish_L).
        extinguish = np.zeros(window.fuel.shape, dtype=np.float32)
        for category, litres in fire_cfg["wet"]["extinguish_L"].items():
            extinguish[self.fuel_category == category] = litres
        edge_cap = np.where(window.fuel >= 0, self.table.max_edge_burn[np.maximum(window.fuel, 0)], 0.0)
        self.fire = FireGrid(
            window.burnable,
            burn_minutes,
            spot_source,
            fire_cfg,
            rng,
            extinguish_L=extinguish,
            edge_burn_cap=edge_cap,
        )
        self.moisture_class = -1
        self._update_conditions(force=True)
        self.ignition_times = sc.ignition_times or [0] * len(sc.ignitions)
        # Sampled episodes have exactly one fire (D121); the frozen v1 sets can still hold a second, delayed one.
        for (r, c), t0 in zip(sc.ignitions, self.ignition_times, strict=True):
            if t0 <= 0:  # later ignitions start in _physics_minute
                self.fire.ignite(np.array([r]), np.array([c]))

        # Logistics points (metres in the window frame; may be off-map).
        ir, ic = sc.ignitions[0]
        fx, fy = cell_center(ir, ic)
        staging_dist = units_cfg["crew"]["staging_distance_cells"] * CELL_SIZE_M
        sx, sy = offset_point(fx, fy, self.wind_from, staging_dist)  # upwind of the fire = safer
        self.staging = (float(np.clip(sx, 60, self.size_m - 60)), float(np.clip(sy, 60, self.size_m - 60)))
        # Trucks follow passable terrain; staging and water points sit where a truck can park.
        self.router = GroundRouter(window.elevation, window.landcover, units_cfg["crew"]["routing"])
        self.staging = self.router.nearest_passable(*self.staging)
        center = self.size_m / 2
        # Real geography on real tiles (Phase 4b, D101): nearest Air Force base, real dip sites, roadside water
        # points. Synthetic maps (and real_geography.enabled: false) keep the old random rules.
        geo_cfg = self.cfg["scenario"]["real_geography"]
        real = bool(geo_cfg["enabled"]) and georeferenced(window)
        self.places: dict = {}
        # Bases, no patrol (team decision 2026-10-14): the helibase is off-map; crews start at the Civil Defense
        # station (snapped to a drivable cell if on-map).
        if real:
            base = nearest_place(units_cfg["helicopter"]["bases"], window)
            self.heli_base = (base["x"], base["y"])
            self.places["helibase"] = {k: base[k] for k in ("name", "x", "y", "dist_km")}
        else:
            self.heli_base = offset_point(
                center, center, sc.helibase["bearing_deg"], sc.helibase["dist_km"] * 1000.0
            )
        # Phase 4d (D100, D103): on a real tile with a road layer the engines drive only on the road graph and their
        # crews walk (passable cells, walk factor × Tobler); the station and staging sit on a road cell.
        has_roads = real and window.road_class is not None
        roads_cfg = units_cfg["roads"]
        self.roads = (
            RoadGraph(window.road_class, roads_cfg["speed_kmh"], roads_cfg["bridge_gap_cells"])
            if has_roads
            else None
        )
        if self.roads is not None and self.roads.n_road_cells == 0:
            self.roads = None
        # D123: the real road lines of the window (the same ones the viewer draws), and the trucks' anchors on them.
        self.road_pieces: list[dict] = []
        if self.roads is not None and window.road_ways is not None:
            self.road_pieces = window_roads(
                window.road_ways, tuple(window.meta["window_origin"]), self.n_cells,
                int(window.meta.get("rot90", 0)), bool(window.meta.get("flip", False)),
            )  # fmt: skip
            self.roads.set_geometry(self.road_pieces)
        self.walk_router = (
            GroundRouter(window.elevation, window.landcover, units_cfg["crew"]["walking"])
            if self.roads
            else None
        )
        self.claims: dict = {}  # engine uid → claimed park / target cell (no stacking, 4d)
        self.station = tuple(float(v) for v in sc.station_xy)
        if 0 <= self.station[0] < self.size_m and 0 <= self.station[1] < self.size_m:
            self.station = self._on_road(self.router.nearest_passable(*self.station), main_only=True)
        self.staging = self._on_road(self.staging, main_only=True)
        if real:  # dippable water of the window + the real off-map sites; helicopters use the nearest
            dips = np.argwhere(dippable_cells(window, geo_cfg["dip_min_width_cells"]))
            on_map = [cell_center(r, c) for r, c in dips[:: max(1, len(dips) // 200)]]
            off_map = offmap_dip_sites(window, geo_cfg["dip_sites"])
            self.dip_sites = np.array(on_map + [(d["x"], d["y"]) for d in off_map])
            self.places["dip_sites"] = off_map
            self.places["dip_cells_in_window"] = len(dips)
        elif (dips := np.argwhere(window.dip_site)).size and self.cfg["scenario"]["prefer_real_dip_sites"]:
            self.dip_sites = np.array([cell_center(r, c) for r, c in dips[:: max(1, len(dips) // 200)]])
        else:
            self.dip_sites = np.array(
                [offset_point(center, center, float(rng.uniform(0, 360)), sc.dip_distance_km * 1000)]
            )
        wps = np.argwhere(window.water_point)
        if wps.size:
            road_m = units_cfg["roads"]["water_point_road_m"]
            points = []
            for r, c in wps:  # on the nearest drivable road cell (D95 rule), else the nearest passable cell
                road = roadside_cell(window.road_class, int(r), int(c), road_m) if real else None
                points.append(
                    cell_center(*road) if road else self.router.nearest_passable(*cell_center(r, c))
                )
            self.water_points = np.array(points)
        else:
            away = (self.wind_from + 180.0 + 180.0) % 360  # further upwind, away from the fire
            self.water_points = np.array(
                [offset_point(*self.staging, away, units_cfg["crew"]["offmap_water_point_km"] * 1000)]
            )

        # Engines fill only at road cells: each water point moved to its nearest road cell (4d).
        self.engine_water_points = np.array([self._on_road(tuple(p)) for p in self.water_points])

        # Units of this episode's fleet fill their slots; they wait at their base until alarm + their own turnout
        # time, then travel for real. Absent slots stay None (masked, all-zero status block).
        self.episode_fleet = self.fleet_override or sc.fleet or parse_fleet(units_cfg["fleet"])
        slots = fleet_slots(fleet_types(self.episode_fleet))
        turnout = list(sc.turnout_min)
        if len(turnout) != len(slots):  # a hand-picked fleet on a set entry: its own seeded draws (4c)
            turnout = turnout_draws(
                self.episode_fleet, self.cfg, np.random.default_rng([self.episode_seed, 13])
            )
        self.slot_units: list[Unit | None] = [None] * N_SLOTS
        counts = {t: 0 for t in UnitType}
        for slot, minutes in zip(slots, turnout, strict=True):
            unit_type = self.fleet[slot]
            counts[unit_type] += 1
            n, leave = counts[unit_type], sc.alarm_delay_min + minutes
            if self.cfg["scenario"].get("diagnostics", {}).get("dispatch_at_ignition"):
                leave = 0.0  # report-only diagnostic (no alarm delay, no turnout); never on in training or the tables
            if unit_type == UnitType.HELI:
                unit = Helicopter(slot, n, units_cfg["helicopter"], leave, self.heli_base)
            elif unit_type == UnitType.ENGINE:
                unit = Engine(
                    slot, n, units_cfg["crew"], leave, self.station, units_cfg["roads"]["offmap_speed_kmh"]
                )
            elif unit_type == UnitType.HANDCREW:
                unit = HandCrew(
                    slot,
                    n,
                    units_cfg["handcrew"],
                    leave,
                    self.station,
                    units_cfg["roads"]["offmap_speed_kmh"],
                )
            else:
                unit = Drone(slot, n, units_cfg["drone"], leave, self.station)
            self.slot_units[slot] = unit
        self.units: list[Unit] = [u for u in self.slot_units if u is not None]

        # Bookkeeping
        self.value_lost = 0.0
        self.water_used = 0.0
        self.crews_caught = 0
        self.escaped = False
        self.border_first_min: int | None = None  # G5: first minute the fire reached the window border
        self.terminal_value_counted = False
        self.cutoff = {"burning_at_cutoff_ha": 0.0, "value_at_risk_at_cutoff": 0.0}
        self.threat = self._threat(self.fire.state)
        self.threat_t = self.t
        self.static = static_channels(
            window.elevation, self.tan_slope, window.value, ~window.burnable, self.pooler
        )
        self.partial = obs_mode_is_drone(self.cfg["scenario"]["obs_mode"])
        self.seen_now = np.ones((self.n_cells, self.n_cells), dtype=np.float32)
        self.belief = self.fire.state.copy()
        self.forecast = self._forecast()
        self.decision: dict | None = None  # the last decision log (info["decision"], episode `decision`)
        if self.record:
            self.recorder = EpisodeRecorder(self._episode_header(), initial=self.fire.state)
            self._record_frame([])

    # ================================================================ time & weather
    @property
    def hour(self) -> float:
        return (self.scenario.start_hour + self.t / 60.0) % 24.0

    def is_night(self) -> bool:
        return in_hours(self.hour, self.cfg["units"]["helicopter"]["night_hours"])

    def _update_conditions(self, force: bool = False) -> bool:
        """Recompute the ROS field when the moisture class (daily cycle) or the wind changed.

        Returns True only for the scheduled wind SHIFT (an event in the episode file); the slow wind walk (S9)
        changes the wind every `walk.update_min` minutes without an event."""
        shift = self.scenario.wind_shift
        shifted = bool(shift and self.t == shift["t_min"])
        if shifted:
            self.mean_wind_from = shift["new_from_deg"]
            self.mean_wind_speed = shift.get("new_speed_mps", self.mean_wind_speed)
        walked = self.wind_walk is not None and self.t > 0 and self.t % self.wind_walk.cfg["update_min"] == 0
        if walked:
            self.wind_walk.advance()
        if shifted or walked:
            self.wind_speed, self.wind_from = self._wind_now()
        wind_changed = shifted or walked
        m_class = class_at(self.base_moisture, self.hour, self.cfg["fire"])
        if force or wind_changed or m_class != self.moisture_class:
            self.moisture_class = m_class
            ros, crown = directional_ros(
                self.table, self.window.fuel, self.window.load_mult, m_class,
                self.wind_speed, self.wind_from, self.tan_slope, self.upslope, return_crown=True,
            )  # fmt: skip
            heat = self.table.flaming_heat(self.window.fuel, self.window.load_mult, m_class)
            self.fire.set_conditions(ros, self.wind_speed, self.wind_from, crown=crown, flaming_heat=heat)
        return shifted

    def _wind_now(self, ahead_min: float = 0.0) -> tuple[float, float]:
        """(speed, from-direction) now, or the expected value `ahead_min` minutes ahead: mean wind + walk."""
        if self.wind_walk is None:
            return self.mean_wind_speed, self.mean_wind_from
        return self.wind_walk.apply(self.mean_wind_speed, self.mean_wind_from, ahead_min)

    def _forecast(self) -> tuple[float, float]:
        """Noisy 1-hour-ahead wind forecast: the expected wind in 60 min (mean wind, a scheduled shift, and the
        wind walk's current offset decayed over the hour, S9) plus forecast noise."""
        noise = self.cfg["scenario"]["wind"]["forecast_noise"]
        wind_speed, wind_from = self._wind_now(ahead_min=60.0)
        shift = self.scenario.wind_shift
        if shift and self.t < shift["t_min"] <= self.t + 60:
            mean = (shift.get("new_speed_mps", self.mean_wind_speed), shift["new_from_deg"])
            wind_speed, wind_from = (
                self.wind_walk.apply(*mean, ahead_min=60.0) if self.wind_walk is not None else mean
            )
        speed = max(wind_speed + self.np_random.normal(0, noise["speed_sigma_mps"]), 0.0)
        return float(speed), float((wind_from + self.np_random.normal(0, noise["dir_sigma_deg"])) % 360)

    # ================================================================ step
    def step(self, action):
        action = np.asarray(action, dtype=np.int64).reshape(-1)
        masks = self._mode_masks()
        entries = []
        for unit in self.units:  # present units only: an absent slot's action is ignored
            sector, mode = int(action[2 * unit.slot]), int(action[2 * unit.slot + 1])
            masked = not masks[unit.slot][mode]
            if masked:
                mode = unit.default_mode()  # baselines may send masked actions; fall back safely
            unit.set_order(sector % N_SECTORS, mode)
            entries.append(
                {"id": unit.uid, "order": [unit.order_sector, MODES[unit.unit_type](unit.order_mode).name],
                 "new_order": bool(unit.order_changed), "masked": masked}
            )  # fmt: skip
        # Decision log (format v2): every unit's order at this decision minute; what the script makes of it
        # (reason, target, ETA) is filled in after the first minute, once each unit has acted on it.
        self.decision = {"k": self.t // DECISION_EVERY_MIN, "t": self.t, "units": entries}
        if self.record:
            self.recorder.decide(self.decision)

        flight_before = self._flight_min()
        value_before, caught_before = self.value_lost, self.crews_caught
        terminated = False
        for minute in range(DECISION_EVERY_MIN):
            terminated = self._physics_minute()
            if minute == 0:
                for entry, unit in zip(entries, self.units, strict=True):
                    entry.update(unit.report(self.t))
            if terminated:
                break
        truncated = not terminated and self.t >= EPISODE_MAX_MIN
        if truncated or self.escaped:
            # D10 (Q7): still-burning cells at the cutoff (6 h, or the moment of escape) are an EVALUATION metric; at
            # truncation the training reward leaves them to the critic's bootstrap unless
            # count_burning_at_truncation is switched on; at escape the escape penalty stands for them.
            burning = self.fire.state == CellState.BURNING
            self.cutoff = {
                "burning_at_cutoff_ha": float(burning.sum() * CELL_AREA_HA),
                "value_at_risk_at_cutoff": float(self.window.value[burning].sum()),
            }
        if truncated:
            if self.cfg["reward"]["count_burning_at_truncation"] and not self.terminal_value_counted:
                self.value_lost += self.cutoff["value_at_risk_at_cutoff"]
                self.terminal_value_counted = True

        self.threat = self._threat(self._known_state())
        self.threat_t = self.t
        self.forecast = self._forecast()
        reward, terms = decision_reward(
            self.value_lost - value_before,
            self._flight_min() - flight_before,
            self.crews_caught - caught_before,
            terminated and not self.escaped,  # fire out (an escape also terminates, without the bonus)
            self.cfg["reward"],
            escaped=self.escaped,
        )
        info = self._info(terms)
        if self.record and (terminated or truncated):
            self.recorder.finish(self._ending(info, truncated))
        return self._observation(), reward, terminated, truncated, info

    def _ending(self, info: dict, truncated: bool, stopped: bool = False) -> dict:
        """How the episode ended (format v2 `ending`): the reason, the burning border cells of an escape and the
        totals. `stopped`: the recording script ended it early (no end was reached)."""
        reason = (
            "stopped" if stopped else "escaped" if self.escaped else "time_limit" if truncated else "fire_out"
        )
        state, last = self.fire.state, self.n_cells - 1
        border = np.zeros(state.shape, dtype=bool)
        border[[0, last], :] = True
        border[:, [0, last]] = True
        escape_cells = np.flatnonzero(border & (state == CellState.BURNING)) if self.escaped else []
        return {
            "t": self.t,
            "reason": reason,
            "escape_cells": [int(i) for i in escape_cells],
            "burned_ha": round(info["burned_ha"], 2),
            "value_lost": round(info["value_lost"], 1),
            "crews_caught": int(info["crews_caught"]),
        }

    def _physics_minute(self) -> bool:
        """One sim-minute: weather update → units act → fire spreads → crews safe? → frame."""
        wind_shifted = self._update_conditions()
        ctx = self._context()
        if wind_shifted:
            ctx.events.append(
                {"type": "wind_shift", "x": self.size_m / 2, "y": self.size_m / 2, "dir": self.wind_from}
            )
        seen = np.zeros((self.n_cells, self.n_cells), dtype=bool)
        for unit in self.units:
            unit.start_minute()  # episode `path`: what the unit moves along in this minute (Phase 4g)
            unit.tick(ctx, 1.0)
            if isinstance(unit, Drone) and unit.revealed is not None:
                seen |= unit.revealed
        for (
            r,
            c,
            uid,
        ) in self.fire.take_extinguished():  # D135: water put these BURNING cells out (BURNED for good)
            ctx.events.append(
                {"type": "extinguish", "x": (c + 0.5) * CELL_SIZE_M, "y": (r + 0.5) * CELL_SIZE_M,
                 "cell": r * self.n_cells + c, "unit": uid}
            )  # fmt: skip
        result = self.fire.step(1.0)
        for spot in result.spot_cells:
            r, c = divmod(int(spot), self.n_cells)
            ctx.events.append({"type": "spot", "x": (c + 0.5) * CELL_SIZE_M, "y": (r + 0.5) * CELL_SIZE_M})
        for unit in self.units:
            if isinstance(unit, Crew) and unit.check_caught(ctx):
                self.crews_caught += 1
        self.value_lost += float(self.window.value.ravel()[result.newly_burned].sum())
        self.water_used += ctx.water_used_L
        self.t += 1
        # A delayed ignition (e.g. the second fire of a test scenario) is lit once t0 minutes have passed,
        # just as the first fire is lit before minute 0.
        for (r, c), t0 in zip(self.scenario.ignitions, self.ignition_times, strict=True):
            if t0 > 0 and self.t == t0:
                self.fire.ignite(np.array([r]), np.array([c]))
                ctx.events.append(
                    {"type": "ignite", "x": (c + 0.5) * CELL_SIZE_M, "y": (r + 0.5) * CELL_SIZE_M}
                )
        self._update_belief(seen)
        if self._border_burning(ctx.events):
            self.escaped = True  # contract v2: initial attack failed, the episode ends this minute
        if self.record:
            self._record_frame(ctx.events)
        if self.escaped:
            return True
        pending = any(t0 > self.t for t0 in self.ignition_times)  # a later fire is still to come
        return self.fire.is_out() and not pending

    def _border_burning(self, events: list[dict]) -> bool:
        """True if the fire has ESCAPED; adds an 'escape' event at a burning border cell.

        G5 (D152, Phase 5): the fire has escaped once it has held the window border: at least
        `scenario.escape.border_cells` border cells have burned (put-out cells do not count), the first of them at least
        `scenario.escape.hold_min` minutes ago, and a border cell is still burning now. One cell touching the border, or
        a border fire the crews put out, no longer ends the episode (before: the first burning border cell did)."""
        state, last = self.fire.state, self.n_cells - 1
        rule = self.cfg["scenario"].get("escape")
        if rule:
            border = np.zeros(state.shape, dtype=bool)
            border[[0, last], :] = True
            border[:, [0, last]] = True
            lit = border & np.isin(state, (CellState.BURNING, CellState.BURNED)) & ~self.fire.extinguished
            if lit.any() and self.border_first_min is None:
                self.border_first_min = self.t
            burning_now = bool((border & (state == CellState.BURNING)).any())
            held = self.border_first_min is not None and self.t - self.border_first_min >= rule["hold_min"]
            if not (int(lit.sum()) >= rule["border_cells"] and held and burning_now):
                return False
        for name, line in (
            ("top", state[0]),
            ("bottom", state[last]),
            ("left", state[:, 0]),
            ("right", state[:, last]),
        ):
            hits = np.flatnonzero(line == CellState.BURNING)
            if hits.size:
                k = int(hits[0])
                r, c = {"top": (0, k), "bottom": (last, k), "left": (k, 0), "right": (k, last)}[name]
                events.append({"type": "escape", "x": (c + 0.5) * CELL_SIZE_M, "y": (r + 0.5) * CELL_SIZE_M})
                return True
        return False

    def _on_road(self, xy: tuple[float, float], main_only: bool = False) -> tuple[float, float]:
        """Point on the real road line (the anchor, D123) of the road cell nearest to an on-map point (unchanged
        without a road graph or off the map); `main_only`: on the largest piece of the network (station, staging:
        every engine must reach them)."""
        if self.roads is None or not (0 <= xy[0] < self.size_m and 0 <= xy[1] < self.size_m):
            return (float(xy[0]), float(xy[1]))
        cell = self.roads.nearest_road_cell(int(xy[1] // CELL_SIZE_M), int(xy[0] // CELL_SIZE_M), main_only)
        return self.roads.anchor(cell)

    def _threat(self, state: np.ndarray) -> np.ndarray:
        """Threat map (obs channel 9, helicopter targets) on the grid set by scenario.threat.pool (D88)."""
        return threat_map(
            state, self.fire.ros, self.fire.wet_left, pool=int(self.cfg["scenario"]["threat"]["pool"])
        )

    def _context(self) -> WorldContext:
        return WorldContext(
            fire=self.fire,
            elevation=self.window.elevation,
            tan_slope=self.tan_slope,
            upslope_deg=self.upslope,
            fuel_category=self.fuel_category,
            value=self.window.value,
            threat=self.threat,
            wind_speed_mps=self.wind_speed,
            wind_from_deg=self.wind_from,
            hour=self.hour,
            t_min=self.t,
            staging_xy=self.staging,
            heli_base_xy=self.heli_base,
            dip_sites_xy=self.dip_sites,
            water_points_xy=self.water_points,
            rng=self.np_random,
            router=self.router,
            roads=self.roads,
            walk_router=self.walk_router,
            engine_water_points_xy=self.engine_water_points,
            claims=self.claims,
            arrival_min=self._arrival_now(),
        )

    def _arrival_now(self) -> np.ndarray:
        """Minutes from now until the fire reaches each cell, from the last decision's threat map (Phase 4e):
        arrival = (1 − threat) × horizon, minus the minutes since that map was made; inf where threat is 0."""
        arrival = np.where(self.threat > 0, (1.0 - self.threat) * THREAT_HORIZON_MIN, np.inf)
        return np.maximum(arrival - (self.t - self.threat_t), 0.0)

    # ================================================================ partial observability (v2)
    def _update_belief(self, seen_by_drones: np.ndarray) -> None:
        """v1: everything is seen. v2: only drone footprints + 3 cells around crews are seen this step."""
        if not self.partial:
            self.seen_now = np.ones((self.n_cells, self.n_cells), dtype=np.float32)
            return
        seen = seen_by_drones.copy()
        for unit in self.units:
            if isinstance(unit, Crew) and unit.available(self.t):
                r, c = (
                    int(np.clip(unit.y // CELL_SIZE_M, 0, self.n_cells - 1)),
                    int(np.clip(unit.x // CELL_SIZE_M, 0, self.n_cells - 1)),
                )
                seen[max(r - 3, 0) : r + 4, max(c - 3, 0) : c + 4] = True
        self.belief[seen] = self.fire.state[seen]
        own = np.isin(
            self.fire.state, [CellState.WET, CellState.FIREBREAK]
        )  # our own actions are always known
        self.belief[own] = self.fire.state[own]
        self.seen_now = seen.astype(np.float32)

    def _known_state(self) -> np.ndarray:
        return self.belief if self.partial else self.fire.state

    # ================================================================ observation, masks, info
    def _observation(self) -> dict:
        grid = build_grid(
            self._known_state(), self.fire.wet_left, self.cfg["fire"]["wet"]["duration_min"],
            self.fire.ros, self.cfg["fire"]["spread"]["ros_norm_m_min"], self.threat, self.static,
            self.units, self.seen_now, self.pooler,
        )  # fmt: skip
        vec = build_vec(
            self.hour, self.cfg["units"]["helicopter"]["night_hours"], self.wind_speed, self.wind_from,
            *self.forecast, self.scenario.moisture, self.slot_units, self.t, self.is_night(), self.n_cells,
        )  # fmt: skip
        return {"grid": grid, "vec": np.clip(vec, -5.0, 5.0)}

    def _mode_masks(self) -> list[np.ndarray]:
        """Allowed modes per slot (all 13). Impossible actions are masked (§5.6); an absent slot has only its no-op."""
        masks = []
        night = self.is_night()
        for slot, unit in enumerate(self.slot_units):
            if unit is None:
                m = np.zeros(len(MODES[self.fleet[slot]]), dtype=bool)
                m[NO_OP_MODE[self.fleet[slot]]] = True
                masks.append(m)
                continue
            m = np.ones(len(MODES[unit.unit_type]), dtype=bool)
            if unit.unit_type == UnitType.HELI and night:
                m[:] = False
                m[HeliMode.HOLD] = True  # grounded: no DROP / REFILL after dark
            elif unit.unit_type in (UnitType.ENGINE, UnitType.HANDCREW) and unit.injured:
                m[:] = False
                m[NO_OP_MODE[unit.unit_type]] = True  # RETREAT
            elif unit.unit_type == UnitType.DRONE and not self.cfg["units"]["drone"]["enabled"]:
                m[:] = False
                m[DroneMode.RETURN] = True
            masks.append(m)
        return masks

    def action_masks(self) -> np.ndarray:
        """Flat boolean mask over all MultiDiscrete choices — the format sb3-contrib MaskablePPO expects."""
        parts = []
        absent_sector = np.zeros(N_SECTORS, dtype=bool)
        absent_sector[0] = True
        for unit, m in zip(self.slot_units, self._mode_masks(), strict=True):
            parts += [np.ones(N_SECTORS, dtype=bool) if unit is not None else absent_sector, m]
        return np.concatenate(parts)

    def _flight_min(self) -> float:
        return float(sum(u.airborne_min for u in self.units if isinstance(u, Helicopter)))

    def _front_peak(self) -> tuple[float, float]:
        """How hot the front is now, at its hottest burning cell (D139): fireline intensity (kW/m) and Byram flame
        length (m). 0, 0 when nothing burns."""
        rows, cols = np.nonzero(self.fire.state == CellState.BURNING)
        peak = float(self.fire.fireline_intensity(rows, cols).max()) if rows.size else 0.0
        line = self.cfg["fire"]["fireline"]
        return peak, line["byram_coefficient"] * peak ** line["byram_exponent"]

    def _info(self, reward_terms: dict) -> dict:
        state = self.fire.state
        affected = int(np.isin(state, [CellState.BURNING, CellState.BURNED]).sum())
        peak, flame = self._front_peak()
        return {
            "fireline_intensity_max_kW_m": peak,
            "flame_length_max_m": flame,
            "burned_ha": affected * CELL_AREA_HA,
            "value_lost": self.value_lost,
            "water_used_L": self.water_used,
            "flight_min": self._flight_min(),
            "crew_min": float(sum(u.busy_min for u in self.units if isinstance(u, Crew))),
            "fire_out": self.fire.is_out(),
            "escaped": self.escaped,
            "units": [
                dict(
                    u.to_frame([m.name for m in MODES[u.unit_type]]),
                    fuel=round(u.fuel_fraction(), 3),
                    available=u.available(self.t),
                )
                for u in self.units
            ],  # fmt: skip
            "crews_caught": self.crews_caught,
            "fleet": fleet_label(self.episode_fleet),
            **self.cutoff,
            "crown_cells": int(self.fire.crown.sum()),
            "sim_version": self.cfg["sim"]["sim_version"],
            "t_min": self.t,
            "reward_terms": reward_terms,
            "decision": self.decision,  # format v2: the last decision log (None after reset)
        }

    # ================================================================ recording & rendering
    def _record_frame(self, events: list[dict]) -> None:
        affected = int(np.isin(self.fire.state, [CellState.BURNING, CellState.BURNED]).sum())
        self.recorder.record(
            t=self.t,
            state=self.fire.state,
            units=[self._unit_entry(u) for u in self.units],
            events=events,
            wind={"speed": round(self.wind_speed, 2), "dir": round(self.wind_from, 1)},
            metrics={
                "burned_ha": round(affected * CELL_AREA_HA, 2),
                "value_lost": round(self.value_lost, 2),
                "water_used_L": round(self.water_used, 1),
                "flight_min": round(self._flight_min(), 1),
                "hour": round(self.hour, 3),
                # v2 amendment (D159, no version bump): the longest flame on the front this minute, metres
                "flame_length_max_m": round(self._front_peak()[1], 2),
            },
        )

    def _unit_entry(self, unit: Unit) -> dict:
        """One unit in an episode frame (format v2, `EPISODE_UNIT_KEYS`): the frame dict with `water` as `water_L`, this
        minute's `path`, what it does (`reason`, `target`) and its fuel (helicopter fuel / drone battery minutes;
        null for ground units). Engines also carry `crew` (on foot, with its own path; null while aboard)."""
        entry = unit.to_frame([m.name for m in MODES[unit.unit_type]])
        entry["water_L"] = entry.pop("water")
        entry["path"] = unit.path()
        report = unit.report(self.t)
        entry["reason"], entry["target"] = report["reason"], report["target"]
        if isinstance(unit, Helicopter):
            entry["fuel"] = round(unit.fuel_min, 1)
        elif isinstance(unit, Drone):
            entry["fuel"] = round(unit.battery_min, 1)
        else:
            entry["fuel"] = None
        return entry

    def _episode_header(self) -> dict:
        """Header of the episode file (format v2, phase4_design §4 / `EPISODE_HEADER_KEYS`): who played, the exact
        simulator, where the window lies on the real tile, timing, weather, fleet and places. Plus the v1
        keys `map_id` and `config` (scenario, fleet, slots, bases) that older readers and the phase-0 tools use."""
        from src.experiments import git_commit

        sc, window = self.scenario, self.window
        meta = window.meta
        origin_utm = None
        if "transform" in meta:  # top-left corner of the window on the tile (before any rotation / flip)
            a, _, x0, _, e, y0 = meta["transform"][:6]
            origin_utm = [round(x0 + sc.window_origin[1] * a, 1), round(y0 + sc.window_origin[0] * e, 1)]
        named = self.places.get("dip_sites", [])

        def dip(x: float, y: float) -> dict:
            hit = next((d for d in named if abs(d["x"] - x) < 1.0 and abs(d["y"] - y) < 1.0), None)
            out = {"x": round(float(x), 1), "y": round(float(y), 1)}
            return dict(out, name=hit["name"], kind=hit["kind"]) if hit else out

        def point(xy: tuple[float, float]) -> dict:
            return {"x": round(float(xy[0]), 1), "y": round(float(xy[1]), 1)}

        base = self.places.get("helibase")
        slots = [{"id": u.uid, "type": UNIT_TYPE_NAMES[u.unit_type], "slot": u.slot} for u in self.units]
        return {
            "run_id": None,  # set by save_recording
            "map_id": window.tile_id,
            "policy": self.policy_name,
            "seed": self.episode_seed,
            "sim_version": self.cfg["sim"]["sim_version"],
            "config_hash": config_hash(self.cfg),
            "git_commit": git_commit(),
            "map": {
                "map_id": window.tile_id,
                "tile_id": sc.tile_id,
                "split": meta.get("split"),
                "window_cells": self.n_cells,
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
                "helibases": [
                    dict(point(self.heli_base), name=base["name"]) if base else point(self.heli_base)
                ],
                "dip_sites": [dip(x, y) for x, y in self.dip_sites],
                "water_points": [point(xy) for xy in self.water_points],
                "stations": [point(self.station)],
                "staging": point(self.staging),
            },
            "statuses": list(UNIT_STATUS_NAMES),
            "config": {
                "sim_version": self.cfg["sim"]["sim_version"],
                "config_hash": config_hash(self.cfg),
                "scenario": sc.to_dict(),
                "fleet": dict(self.episode_fleet),
                "slots": slots,
                # v1: drones are masked; the viewer hides them instead of drawing idle drones (VIEWER_BRIEF V7).
                "drones_enabled": bool(self.cfg["units"]["drone"]["enabled"]),
                # Where units wait before the alarm (metres in the window frame, may be off-map).
                "bases": {
                    "helibase": list(self.heli_base),
                    "station": list(self.station),
                    "staging": list(self.staging),
                },
            },
        }

    def map_json(self) -> dict:
        """The window's map file for the viewer, from the simulator's own data (D123): static layers, every dip site and
        water point the units can use (no cut: the off-map sea/reservoirs come after the window's own water cells, so a
        cut could hide them), the real places' names, the flaming minutes of every cell (the fire engine's own burn
        time, layer `flaming_min`: the viewer's flame / smoulder split is the simulation's) and the road lines the trucks
        drive on (`roads`, the same polylines as `self.road_pieces`)."""
        from src.env.recorder import map_to_json

        extra = {"staging": list(self.staging), "heli_base": list(self.heli_base),
                 "dip_sites": self.dip_sites.round(1).tolist(), "water_points": self.water_points.round(1).tolist(),
                 "places": self.places}  # fmt: skip
        data = map_to_json(self.window, self.window.tile_id, extra)
        data["layers"]["flaming_min"] = np.round(self.burn_minutes, 1).ravel().tolist()
        if self.road_pieces:
            data["roads"] = self.road_pieces
            data["meta"]["roads_source"] = (self.window.road_ways or {}).get("source", "OpenStreetMap")
        return data

    def save_recording(self, out_dir: Path, run_id: str) -> tuple[Path, Path]:
        """Write runs/<run_id>.json.gz and maps/<map_id>.json for the viewer."""
        map_path = out_dir / "maps" / f"{self.window.tile_id}.json"
        map_path.parent.mkdir(parents=True, exist_ok=True)
        map_path.write_text(json.dumps(self.map_json(), separators=(",", ":")), encoding="utf-8")
        self.recorder.header["run_id"] = run_id
        if (
            self.recorder.ending is None
        ):  # the script stopped before the episode ended (e.g. a 2 h direction check)
            self.recorder.finish(self._ending(self._info({}), truncated=False, stopped=True))
        run_path = self.recorder.save(out_dir / "runs" / f"{run_id}.json.gz")
        return map_path, run_path

    def render(self):
        if self.render_mode != "rgb_array":
            return None
        from src.env.debug_view import state_to_rgb

        return state_to_rgb(self.fire.state, self.window)
