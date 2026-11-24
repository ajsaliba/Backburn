"""WildfireEnv — the Gymnasium environment the commander trains in (PROJECT.md §5).

One `step(action)` = one decision = 5 physics minutes:

    orders → for each minute: units.tick → fire.step → crews caught? → metrics → frame
           → threat map → reward → observation → masks

Observation: Dict(grid=float32[14,W/2,W/2], vec=float32[13 + 15·13 = 208]) — contract v2: the fire and units run on a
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

import gymnasium as gym
import numpy as np
from gymnasium import spaces

from src.config import load_config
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
    CellState,
    UnitType,
    fleet_slots,
    obs_cells,
    vec_size,
)
from src.env.fleet import fleet_label, fleet_types, parse_fleet
from src.env.logistics import place_logistics
from src.env.observation import Pooler, build_grid, build_vec, static_channels
from src.env.recorder import EpisodeRecorder, episode_ending, record_minute, start_recording
from src.env.reward import _phase5_reward, decision_reward
from src.env.scenario import (
    Scenario,
    WindWalk,
    sample_scenario,
    scenario_from_spec,
    turnout_draws,
)
from src.env.threat import THREAT_HORIZON_MIN, threat_map
from src.fire.moisture import class_at, class_index, in_hours
from src.fire.ros_field import RosTable, directional_ros
from src.fire.spread import FireGrid
from src.fire.terrain import slope_and_upslope
from src.mapprep.catalog import load_tiles
from src.mapprep.tilemap import TileMap
from src.units.base import Unit, WorldContext
from src.units.registry import build_unit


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
        record: keep an EpisodeRecorder (env.recorder) for the viewer; CHRONICLE (src/env/recorder.py) builds and
            saves it (`save_recording(env, out_dir, run_id)`, `map_file(env)`)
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
            # options["true_north"] (D171): no rot90 / mirror, for the viewer's demo and live episodes. Passed to the
            # map variation as `variation.true_north` on a copy of the config (configs/*.yaml never set it).
            cfg = self.cfg
            if options.get("true_north"):
                scen = dict(cfg["scenario"], variation=dict(cfg["scenario"]["variation"], true_north=True))
                cfg = dict(cfg, scenario=scen)
            self.scenario, self.window = sample_scenario(self.np_random, cfg, tiles)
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
        # D183: minutes past its flaming time a cell may smoulder for a WET neighbour, by fuel (wet.smoulder_allowance_min).
        smoulder = np.zeros(window.fuel.shape, dtype=np.float32)
        for category, minutes in fire_cfg["wet"]["smoulder_allowance_min"].items():
            smoulder[self.fuel_category == category] = minutes
        self.fire = FireGrid(
            window.burnable,
            burn_minutes,
            spot_source,
            fire_cfg,
            rng,
            extinguish_L=extinguish,
            edge_burn_cap=edge_cap,
            smoulder_min=smoulder,
        )
        self.moisture_class = -1
        self._update_conditions(force=True)
        self.ignition_times = sc.ignition_times or [0] * len(sc.ignitions)
        # Sampled episodes have exactly one fire (D121); the frozen v1 sets can still hold a second, delayed one.
        for (r, c), t0 in zip(sc.ignitions, self.ignition_times, strict=True):
            if t0 <= 0:  # later ignitions start in _physics_minute
                self.fire.ignite(np.array([r]), np.array([c]))

        # Logistics points: where staging, the station, the helibase, the water and the roads are (D166). A job of
        # its own, in src/env/logistics.py; the env keeps them as attributes (units, recorder and scripts read them).
        self.logistics = lg = place_logistics(window, sc, self.cfg, self.wind_from, rng)
        self.router, self.walk_router, self.roads, self.road_pieces = (
            lg.router, lg.walk_router, lg.roads, lg.road_pieces,
        )  # fmt: skip
        self.staging, self.station, self.heli_base, self.places = (
            lg.staging,
            lg.station,
            lg.heli_base,
            lg.places,
        )
        self.dip_sites, self.water_points, self.engine_water_points = (
            lg.dip_sites, lg.water_points, lg.engine_water_points,
        )  # fmt: skip
        self.claims: dict = {}  # engine uid → claimed park / target cell (no stacking, 4d)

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
        homes = {"station": self.station, "heli_base": self.heli_base}  # where each type waits (Unit.home)
        counts = {t: 0 for t in UnitType}
        for slot, minutes in zip(slots, turnout, strict=True):
            unit_type = self.fleet[slot]
            counts[unit_type] += 1
            n, leave = counts[unit_type], sc.alarm_delay_min + minutes
            if self.cfg["scenario"].get("diagnostics", {}).get("dispatch_at_ignition"):
                leave = 0.0  # report-only diagnostic (no alarm delay, no turnout); never on in training or the tables
            # VANGUARD's registry picks the script of this type (D163): no unit class is named in the env.
            self.slot_units[slot] = build_unit(unit_type, slot, n, units_cfg, leave, homes)
        self.units: list[Unit] = [u for u in self.slot_units if u is not None]

        # Bookkeeping
        self.value_lost = 0.0
        self.water_used = 0.0
        self.crews_caught = 0
        self.escaped = False
        self.border_first_min: int | None = None  # G5: first minute the fire reached the window border
        self.terminal_value_counted = False
        self._p5_reset_episode()
        self.cutoff = {"burning_at_cutoff_ha": 0.0, "value_at_risk_at_cutoff": 0.0}
        self.threat = self._threat(self.fire.state)
        self.threat_t = self.t
        self.static = static_channels(
            window.elevation, self.tan_slope, window.value, ~window.burnable, self.pooler
        )
        self.partial = self._drone_view(self.cfg["scenario"]["obs_mode"])
        self.seen_now = np.ones((self.n_cells, self.n_cells), dtype=np.float32)
        self.belief = self.fire.state.copy()
        self.forecast = self._forecast()
        self.decision: dict | None = None  # the last decision log (info["decision"], episode `decision`)
        if self.record:
            self.recorder = start_recording(self)  # CHRONICLE: header + frame 0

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

        flight_before = self.flight_min()
        value_before, caught_before = self.value_lost, self.crews_caught
        self._p5 = {"burned": 0.0, "put_out": 0.0, "exposure": 0.0, "burning_min": 0.0}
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
        if self.cfg["reward"].get("scheme", "contract_v2") == "phase5":
            reward, terms = self._p5_reward(
                self.flight_min() - flight_before, self.crews_caught - caught_before, terminated
            )
        else:
            reward, terms = decision_reward(
                self.value_lost - value_before,
                self.flight_min() - flight_before,
                self.crews_caught - caught_before,
                terminated and not self.escaped,  # fire out (an escape also terminates, without the bonus)
                self.cfg["reward"],
                escaped=self.escaped,
            )
        info = self._info(terms)
        if self.record and (terminated or truncated):
            self.recorder.finish(episode_ending(self, truncated))
        return self._observation(), reward, terminated, truncated, info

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
            if unit.revealed is not None:  # cells a unit saw from the air this minute (drones)
                seen |= unit.revealed
        for (
            r,
            c,
            uid,
        ) in self.fire.take_extinguished():  # D135: water put these BURNING cells out (BURNED for good)
            self._p5_put_out(r, c)
            ctx.events.append(
                {"type": "extinguish", "x": (c + 0.5) * CELL_SIZE_M, "y": (r + 0.5) * CELL_SIZE_M,
                 "cell": r * self.n_cells + c, "unit": uid}
            )  # fmt: skip
        result = self.fire.step(1.0)
        for spot in result.spot_cells:
            r, c = divmod(int(spot), self.n_cells)
            ctx.events.append({"type": "spot", "x": (c + 0.5) * CELL_SIZE_M, "y": (r + 0.5) * CELL_SIZE_M})
        for unit in self.units:
            if unit.check_caught(ctx):  # only people on the ground can be caught (Unit.check_caught)
                self.crews_caught += 1
        self.value_lost += float(self.window.value.ravel()[result.newly_burned].sum())
        self._p5_minute(result.newly_burned)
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
            record_minute(self, ctx.events)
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

    def _threat(self, state: np.ndarray) -> np.ndarray:
        """Threat map (obs channel 9, helicopter targets) on the grid set by scenario.threat.pool (D88)."""
        return threat_map(
            state, self.fire.ros, self._wet_delay_min(), pool=int(self.cfg["scenario"]["threat"]["pool"])
        )

    def _wet_delay_min(self) -> np.ndarray:
        """How long each WET cell holds the fire back, for the arrival / threat map (water fix 1, 2026-11-15).

        Not the whole wet time: once less than the fade time F (= duration × fade_fraction) is left, the fire already
        creeps in at a rising rate (D135). Fully wet part + the progress a front loses during the fade:
            delay = max(wet_left − F, 0) + min(wet_left, F)² / (2 F)
        (the lost progress is ∫ (1 − fade) dt = f² / 2F over the last f minutes of fade). Exact for a front that crosses
        the cell after the fade ends; a fast front that crosses during the fade is held a few minutes less. Before this,
        the map added the whole wet_left: a 51 min hose wetting promised 51 min while the fire could enter after 21."""
        wet = self.cfg["fire"]["wet"]
        fade = float(wet["duration_min"]) * float(wet.get("fade_fraction", 0.0))
        left = self.fire.wet_left.astype(np.float64)
        if fade <= 0.0:
            return left
        part = np.minimum(left, fade)
        return np.maximum(left - fade, 0.0) + part * part / (2.0 * fade)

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
            if unit.ground_crew and unit.available(self.t):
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
            # Each type knows its own rule (heli grounded at night, caught crew, disabled drone): Unit.allowed_modes.
            masks.append(unit.allowed_modes(night))
        return masks

    def action_masks(self) -> np.ndarray:
        """Flat boolean mask over all MultiDiscrete choices — the format sb3-contrib MaskablePPO expects."""
        parts = []
        absent_sector = np.zeros(N_SECTORS, dtype=bool)
        absent_sector[0] = True
        for unit, m in zip(self.slot_units, self._mode_masks(), strict=True):
            parts += [np.ones(N_SECTORS, dtype=bool) if unit is not None else absent_sector, m]
        return np.concatenate(parts)

    def flight_min(self) -> float:
        """Helicopter minutes airborne so far (reward term, info, recorded metrics)."""
        return float(sum(u.airborne_min for u in self.units))  # ground units stay at 0 (Unit.airborne_min)

    @staticmethod
    def _drone_view(mode: str) -> bool:
        """`scenario.obs_mode` (D170): "full" (true fire state) → False, "drone" (fire known only where drones and crews
        see it, channel 13 = seen mask) → True; anything else is refused. The observation shape is the same in both."""
        if mode not in ("full", "drone"):
            raise ValueError(f"scenario.obs_mode must be 'full' or 'drone', got {mode!r}")
        return mode == "drone"

    def _front_peak(self) -> tuple[float, float]:
        """How hot the front is now, at its hottest burning cell (D139): fireline intensity (kW/m) and Byram flame
        length (m). 0, 0 when nothing burns."""
        rows, cols = np.nonzero(self.fire.state == CellState.BURNING)
        peak = float(self.fire.fireline_intensity(rows, cols).max()) if rows.size else 0.0
        line = self.cfg["fire"]["fireline"]
        return peak, line["byram_coefficient"] * peak ** line["byram_exponent"]

    # ================================================================ Phase 5 reward bookkeeping (D216)
    def _p5_reset_episode(self) -> None:
        """Per-episode state of the Phase 5 reward: village cells, exposure already charged per cell, value lost."""
        village = float(self.cfg["tiles"]["value_weights"]["village"])
        self._village = np.isclose(self.window.value, village) & self.window.burnable
        self._charged = np.zeros(self.window.value.shape, dtype=np.float64)  # exposure value already lost per cell
        self._p5_lost = 0.0  # episode total of burned + put out + exposure (value units)
        self._p5 = {"burned": 0.0, "put_out": 0.0, "exposure": 0.0, "burning_min": 0.0}

    def _p5_put_out(self, r: int, c: int) -> None:
        """A cell water put out: `put_out_fraction` of its value is lost (less what exposure already took)."""
        frac = float(self.cfg["reward"]["phase5"]["put_out_fraction"])
        lost = max(frac * float(self.window.value[r, c]) - self._charged[r, c], 0.0)
        self._charged[r, c] += lost
        self._p5["put_out"] += lost

    def _p5_minute(self, newly_burned: np.ndarray) -> None:
        """After the fire's minute: burned-out cells lose the rest of their value; unburned village cells next to a
        burning cell lose `village_exposure_per_10min` / 10 of their value per minute (never more than the value)."""
        value, charged = self.window.value, self._charged
        rows, cols = np.unravel_index(newly_burned, value.shape)
        rest = np.maximum(value[rows, cols] - charged[rows, cols], 0.0)
        charged[rows, cols] += rest
        self._p5["burned"] += float(rest.sum())
        state = self.fire.state
        burning = state == CellState.BURNING
        self._p5["burning_min"] += float(burning.sum())
        near = burning.copy()  # a burning cell in the 8-neighbourhood
        near[1:, :] |= burning[:-1, :]
        near[:-1, :] |= burning[1:, :]
        near2 = near.copy()
        near2[:, 1:] |= near[:, :-1]
        near2[:, :-1] |= near[:, 1:]
        exposed = self._village & near2 & ((state == CellState.UNBURNED) | (state == CellState.WET))
        if exposed.any():
            rate = float(self.cfg["reward"]["phase5"]["village_exposure_per_10min"]) / 10.0
            loss = np.minimum(rate * value[exposed], np.maximum(value[exposed] - charged[exposed], 0.0))
            charged[exposed] += loss
            self._p5["exposure"] += float(loss.sum())

    def _p5_reward(self, flight_min: float, crews_caught: int, terminated: bool) -> tuple[float, dict]:
        """The decision's Phase 5 reward (`reward._phase5_reward`); the escape penalty is the largest of the value in
        the fire's projected path (Σ value × threat over the cells it has not reached), 2 × the value lost so far and
        3 × the burn-on estimate (D225: what the fire would still burn before the 6 h limit)."""
        m = dict(self._p5)
        self._p5_lost += m["burned"] + m["put_out"] + m["exposure"]
        c = self.cfg["reward"]["phase5"]
        escape_value = 0.0
        if self.escaped:
            threat = self.threat
            if threat.shape != self.window.value.shape:
                k = self.window.value.shape[0] // threat.shape[0]
                threat = np.repeat(np.repeat(threat, k, axis=0), k, axis=1)
            state = self.fire.state
            ahead = (state == CellState.UNBURNED) | (state == CellState.WET)
            projected = float((self.window.value * threat)[ahead].sum())
            escape_value = max(
                projected, float(c["escape_burned_factor"]) * self._p5_lost,
                float(c["escape_burn_on_factor"]) * self._burn_on_value(ahead),
            )  # fmt: skip
        m.update(
            flight_min=flight_min, crews_caught=crews_caught, fire_out=terminated and not self.escaped,
            escaped=self.escaped, escape_value=escape_value,
        )  # fmt: skip
        return _phase5_reward(m, self.cfg["reward"])

    def _burn_on_value(self, ahead: np.ndarray) -> float:
        """Burn-on estimate (D225): the value of the unburned cells the fire reaches before the episode limit (arrival
        from the last threat map ≤ the minutes left), unweighted, so escaping early is never cheaper than burning on."""
        arrival = self._arrival_now()
        if arrival.shape != self.window.value.shape:
            k = self.window.value.shape[0] // arrival.shape[0]
            arrival = np.repeat(np.repeat(arrival, k, axis=0), k, axis=1)
        reached = ahead & (arrival <= max(EPISODE_MAX_MIN - self.t, 0.0))
        return float(self.window.value[reached].sum())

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
            "flight_min": self.flight_min(),
            "crew_min": float(sum(u.busy_min for u in self.units if u.ground_crew)),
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

    # ================================================================ rendering
    def render(self):
        if self.render_mode != "rgb_array":
            return None
        from src.env.debug_view import state_to_rgb

        return state_to_rgb(self.fire.state, self.window)
