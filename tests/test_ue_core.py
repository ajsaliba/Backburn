"""The C++ / Unreal Engine simulator must be the SAME simulator as the Python one (docs/how-unreal-works.md).

The core that Unreal compiles (unreal/WildfireSim/Plugins/WildfireCore/Source/WildfireCore/Private/Core) is
built standalone (scripts/build_ue_core.py) and driven through the same bridge protocol Unreal serves.
With the random parts switched off (spotting, aim error, forecast noise — everything else, incl. the per-cell
ROS noise, is exported from Python), a whole episode must match Python cell by cell.

Skipped when no C++ compiler/CMake is available.

FROZEN (team decision 2026-10-18, PROJECT.md §16 D59): Python is the only simulator from sim-v2 on; WildfireCore stays at
sim-v1 and is no longer ported, so these parity tests are skipped. They stay in the repo as the record of the sim-v1 port.
"""

from __future__ import annotations

import re
import subprocess
from pathlib import Path

import numpy as np
import pytest

from src import contract
from src.baselines.simple import nearest_flames, random_policy
from src.env.wildfire_env import WildfireEnv

pytestmark = pytest.mark.skip(reason="WildfireCore frozen at sim-v1, decision 2026-10-18")

ROOT = Path(__file__).resolve().parents[1]
CORE_DIR = (
    ROOT
    / "unreal"
    / "WildfireSim"
    / "Plugins"
    / "WildfireCore"
    / "Source"
    / "WildfireCore"
    / "Private"
    / "Core"
)

# Only the random draws are switched off; Python and C++ use different generators for those.
DETERMINISTIC = {
    "fire": {"spotting": {"enabled": False}},
    "units": {"helicopter": {"aim_error_sigma_m": 0.0}},
    "scenario": {"wind": {"forecast_noise": {"speed_sigma_mps": 0.0, "dir_sigma_deg": 0.0}}},
}


@pytest.fixture(scope="session")
def core_built():
    import scripts.build_ue_core as builder

    try:
        builder.build(quiet=True)
    except (RuntimeError, FileNotFoundError, OSError, subprocess.CalledProcessError) as err:
        pytest.skip(f"C++ core not buildable here: {err}")
    return builder


def _pair(overrides: dict, **kwargs):
    from src.ue_bridge import UnrealWildfireEnv

    py = WildfireEnv(config_overrides=overrides, map_source="synthetic", **kwargs)
    ue = UnrealWildfireEnv(transport="headless", config_overrides=overrides, map_source="synthetic", **kwargs)
    return py, ue


# ---------------------------------------------------------------- contract mirror
def test_cpp_contract_mirror_matches_python():
    """WfContract.h is the third mirror of contract v1 (after Python and TypeScript)."""
    text = (CORE_DIR / "WfContract.h").read_text(encoding="utf-8")

    def const(name: str) -> str:
        return re.search(rf"{name} = ([^;]+);", text).group(1).strip()

    assert int(const("kContractVersion")) == contract.CONTRACT_VERSION
    assert float(const("kCellSizeM")) == contract.CELL_SIZE_M
    assert int(const("kMapCells")) == contract.WINDOW_CELLS_V1  # frozen sim-v1 core: contract v1
    assert int(const("kSectorCells")) == contract.sector_cells(contract.WINDOW_CELLS_V1)
    assert int(const("kDecisionEveryMin")) == contract.DECISION_EVERY_MIN
    assert int(const("kEpisodeMaxDecisions")) == contract.EPISODE_MAX_DECISIONS
    assert int(const("kNumChannels")) == contract.N_CHANNELS
    assert int(const("kVecGlobalFields")) == len(contract.VEC_GLOBAL_FIELDS)
    assert int(const("kVecUnitFields")) == len(contract.VEC_UNIT_FIELDS)
    for state in contract.CellState:
        assert re.search(rf"\b{state.name} = {int(state)},", text), state
    for ch in contract.Channel:
        assert re.search(rf"\bCH_{ch.name} = {int(ch)},", text), ch

    def names(array: str) -> list[str]:
        return re.findall(r'"([^"]+)"', re.search(rf"{array} = \{{([^}}]*)\}}", text).group(1))

    assert names("kCellStateNames") == contract.CELL_STATE_NAMES
    assert names("kUnitTypeNames") == contract.UNIT_TYPE_NAMES_V1
    assert names("kUnitStatusNames") == contract.UNIT_STATUS_NAMES_V1
    assert names("kHeliModeNames") == [m.name for m in contract.HeliMode]
    assert names("kCrewModeNames") == [m.name for m in contract.CrewMode]
    assert names("kDroneModeNames") == [m.name for m in contract.DroneMode]
    assert names("kMoistureScenarios") == contract.MOISTURE_SCENARIOS


# ---------------------------------------------------------------- C++ self-tests
def test_cpp_self_tests_pass(core_built):
    """Rothermel vs Anderson (1982), moisture cycle, spread symmetry, wind, firebreaks, water, RNG."""
    assert core_built.run_self_tests() == 0


# ---------------------------------------------------------------- parity
@pytest.mark.parametrize("seed", [0, 1])
def test_reset_matches_python(core_built, seed):
    py, ue = _pair(DETERMINISTIC)
    try:
        obs_p, info_p = py.reset(seed=seed)
        obs_u, info_u = ue.reset(seed=seed)
        d = ue.debug_arrays(["state", "ros", "tan_slope", "upslope", "threat", "ros_factor"])
        np.testing.assert_array_equal(d["state"], py.fire.state)
        np.testing.assert_array_equal(d["tan_slope"], py.tan_slope)
        np.testing.assert_array_equal(d["upslope"], py.upslope)
        np.testing.assert_array_equal(d["ros_factor"], py.fire.ros_factor)
        np.testing.assert_allclose(d["ros"], py.fire.ros, rtol=1e-5, atol=1e-6)
        np.testing.assert_allclose(d["threat"], py.threat, atol=1e-6)
        np.testing.assert_allclose(obs_u["grid"], obs_p["grid"], atol=1e-6)
        np.testing.assert_allclose(obs_u["vec"], obs_p["vec"], atol=1e-6)
        np.testing.assert_array_equal(ue.action_masks(), py.action_masks())
        assert set(info_u) >= set(contract.INFO_KEYS)
    finally:
        ue.close()


@pytest.mark.parametrize(
    "seed, policy, extra",
    [
        (0, "nearest", {}),
        (1, "random", {"units": {"drone": {"enabled": True}}}),
        (2, "random", {"scenario": {"wind": {"shift": {"enabled": True, "time_min": [30, 90]}},
                                    "ignition": {"n_fires": 2}}}),
    ],
)  # fmt: skip
def test_whole_episode_matches_python_cell_by_cell(core_built, seed, policy, extra):
    """Same setup + same actions → same fire, units, water, reward and observation every decision."""
    from src.config import deep_merge

    overrides = deep_merge(DETERMINISTIC, extra)
    py, ue = _pair(overrides)
    choose = nearest_flames if policy == "nearest" else random_policy
    try:
        obs_p, _ = py.reset(seed=seed)
        obs_u, _ = ue.reset(seed=seed)
        rng = np.random.default_rng(seed)
        for _ in range(contract.EPISODE_MAX_DECISIONS):
            action = choose(obs_p, py.action_masks(), py.fleet, rng)
            obs_p, r_p, term_p, trunc_p, info_p = py.step(action)
            obs_u, r_u, term_u, trunc_u, info_u = ue.step(action)
            np.testing.assert_array_equal(ue.debug_arrays(["state"])["state"], py.fire.state)
            assert (term_u, trunc_u) == (term_p, trunc_p)
            assert r_u == pytest.approx(r_p, abs=1e-9)
            for key in ("burned_ha", "value_lost", "water_used_L", "flight_min", "crew_min", "crews_caught"):
                assert info_u[key] == pytest.approx(info_p[key], rel=1e-6, abs=1e-6), key
            for unit_p, unit_u in zip(info_p["units"], info_u["units"], strict=True):
                assert (unit_u["id"], unit_u["status"], unit_u["order"]) == (
                    unit_p["id"],
                    unit_p["status"],
                    unit_p["order"],
                )
                assert unit_u["x"] == pytest.approx(unit_p["x"], abs=0.11)
                assert unit_u["y"] == pytest.approx(unit_p["y"], abs=0.11)
            np.testing.assert_allclose(obs_u["grid"], obs_p["grid"], atol=1e-5)
            np.testing.assert_allclose(obs_u["vec"], obs_p["vec"], atol=1e-5)
            np.testing.assert_array_equal(ue.action_masks(), py.action_masks())
            if term_p or trunc_p:
                break
    finally:
        ue.close()


# ---------------------------------------------------------------- stochastic mode, recorder, gym API
def test_same_seed_gives_identical_episode_in_cpp(core_built):
    """With spotting, aim error and forecast noise ON, the C++ simulator is still reproducible per seed."""
    from src.ue_bridge import UnrealWildfireEnv

    def run() -> list:
        env = UnrealWildfireEnv(transport="headless", map_source="synthetic")
        try:
            obs, _ = env.reset(seed=11)
            rng, out = np.random.default_rng(0), []
            for _ in range(30):
                obs, r, term, trunc, info = env.step(nearest_flames(obs, env.action_masks(), env.fleet, rng))
                out.append((r, info["burned_ha"], info["water_used_L"]))
                if term or trunc:
                    break
            return out
        finally:
            env.close()

    assert run() == run()


def test_cpp_episode_file_rebuilds_the_final_state(core_built, tmp_path):
    """The recorded §10.2 episode (sparse diffs) replays to exactly the simulator's final fire state."""
    from src.ue_bridge import UnrealWildfireEnv

    env = UnrealWildfireEnv(transport="headless", map_source="synthetic", record=True, policy_name="nearest")
    try:
        obs, _ = env.reset(seed=3)
        rng = np.random.default_rng(3)
        for _ in range(20):
            obs, _, term, trunc, _ = env.step(nearest_flames(obs, env.action_masks(), env.fleet, rng))
            if term or trunc:
                break
        episode = env.episode()
        assert list(episode) == contract.EPISODE_TOP_KEYS_V1
        assert set(episode["header"]) >= set(contract.EPISODE_HEADER_KEYS_V1)
        state = np.where(env.local.window.burnable, 0, 5).ravel()
        names = {name: i for i, name in enumerate(contract.CELL_STATE_NAMES)}
        for frame in episode["frames"]:
            assert list(frame) == contract.EPISODE_FRAME_KEYS_V1
            for event in frame["events"]:
                assert event["type"] in contract.EVENT_TYPES
            for idx, name in frame["fire"]:
                state[idx] = names[name]
        final = env.debug_arrays(["state"])["state"].ravel()
        np.testing.assert_array_equal(state, final)
        map_path, run_path = env.save_recording(tmp_path, "ue_test")
        assert map_path.exists() and run_path.exists()
    finally:
        env.close()


def test_unreal_env_passes_gymnasium_checker(core_built):
    from gymnasium.utils.env_checker import check_env

    from src.ue_bridge import UnrealWildfireEnv

    env = UnrealWildfireEnv(transport="headless", map_source="synthetic")
    try:
        check_env(env, skip_render_check=True)
    finally:
        env.close()


def test_cpp_baselines_match_python_baselines(core_built):
    """Unreal's demo mode commands units with C++ ports of baselines 1 and 3: same obs → same action."""
    from src.baselines.simple import do_nothing
    from src.ue_bridge import UnrealWildfireEnv

    env = UnrealWildfireEnv(transport="headless", map_source="synthetic", config_overrides=DETERMINISTIC)
    try:
        obs, _ = env.reset(seed=4)
        rng = np.random.default_rng(0)
        for _ in range(25):
            want = nearest_flames(obs, env.action_masks(), env.fleet, rng)
            got, _ = env.link.request({"cmd": "policy", "name": "nearest"})
            assert got["action"] == want.tolist()
            got, _ = env.link.request({"cmd": "policy", "name": "do_nothing"})
            assert got["action"] == do_nothing(obs, env.action_masks(), env.fleet, rng).tolist()
            obs, _, term, trunc, _ = env.step(want)
            if term or trunc:
                break
    finally:
        env.close()


def test_tcp_transport_speaks_the_bridge_protocol(core_built):
    """The TCP client Python uses for Unreal, through a loopback relay to the headless core (same protocol)."""
    import socket
    import threading

    from src.ue_bridge.transport import HeadlessTransport, TcpTransport

    server = socket.create_server(("127.0.0.1", 0))
    port = server.getsockname()[1]
    core = HeadlessTransport()

    def relay():
        conn, _ = server.accept()
        with conn:
            buf = b""
            while True:
                chunk = conn.recv(1 << 20)
                if not chunk:
                    return
                buf += chunk
                while len(buf) >= 8:
                    h_len, p_len = int.from_bytes(buf[:4], "little"), int.from_bytes(buf[4:8], "little")
                    if len(buf) < 8 + h_len + p_len:
                        break
                    msg, buf = buf[: 8 + h_len + p_len], buf[8 + h_len + p_len :]
                    core._send(msg)
                    rh, rp = (int.from_bytes(core._recv_exact(4), "little") for _ in range(2))
                    conn.sendall(
                        rh.to_bytes(4, "little") + rp.to_bytes(4, "little") + core._recv_exact(rh + rp)
                    )

    thread = threading.Thread(target=relay, daemon=True)
    thread.start()
    link = TcpTransport("127.0.0.1", port, timeout_s=30)
    try:
        hello, _ = link.request({"cmd": "hello"})
        assert hello["contract_version"] == contract.CONTRACT_VERSION
        with pytest.raises(RuntimeError, match="step before reset|unknown command"):
            link.request({"cmd": "no_such_command"})
    finally:
        link.close()
        thread.join(timeout=5)
        server.close()
        core.close()


def test_demo_scenarios_play_in_the_cpp_core(core_built):
    """Every committed Content/Scenarios file loads and runs to the end, as in Unreal's demo mode."""
    exe = next(
        p for p in (ROOT / "unreal/core_build/build").glob("wf_core_server*") if p.suffix in ("", ".exe")
    )
    files = sorted((ROOT / "unreal/WildfireSim/Content/Scenarios").glob("*.json"))
    assert files, "run scripts/export_ue_scenarios.py"
    for path in files:
        out = subprocess.run([str(exe), "--play", str(path)], capture_output=True, text=True, timeout=120)
        assert out.returncode == 0, out.stdout + out.stderr
        assert "after" in out.stdout.splitlines()[-1]
