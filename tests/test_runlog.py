"""COMMANDER training logs (src/agents/_runlog.py, D213): every record names its component; crashes keep a traceback."""

from __future__ import annotations

import json
import logging

import numpy as np
import pytest

pytest.importorskip("sb3_contrib")

from src.agents import _runlog  # noqa: E402
from src.config import read_config_file  # noqa: E402
from src.contract import ACTION_NVEC  # noqa: E402
from src.env.wildfire_env import WildfireEnv  # noqa: E402


@pytest.fixture
def log_dir(tmp_path):
    """Log into tmp_path; remove our handlers afterwards so other tests are not logged."""
    cfg = dict(read_config_file("training")["logging"], file_level="DEBUG", decision_every=5)
    _runlog._setup(tmp_path, "test", cfg, "main", console=False)
    _runlog._set_stage("calm")
    yield tmp_path, cfg
    root = logging.getLogger()
    for handler in [h for h in root.handlers if getattr(h, _runlog._HANDLER_MARK, False)]:
        root.removeHandler(handler)
        handler.close()


def _records(path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def test_an_episode_is_logged_per_component_and_summarised_for_the_learner(log_dir):
    tmp, cfg = log_dir
    env = _runlog._LoggedEnv(WildfireEnv(map_source="synthetic"), cfg, "00")
    env.reset(seed=4)
    rng = np.random.default_rng(0)
    done, info = False, {}
    offsets = np.concatenate([[0], np.cumsum(ACTION_NVEC)[:-1]])
    while not done:  # random allowed orders, so units change orders and move
        mask = env.action_masks()
        action = np.array(
            [rng.choice(np.flatnonzero(mask[o : o + n])) for o, n in zip(offsets, ACTION_NVEC, strict=True)]
        )
        _, _, terminated, truncated, info = env.step(action)
        done = terminated or truncated
    summary = info["episode_log"]  # what the learner aggregates per rollout
    assert summary["ending"] in {"escaped", "fire_out", "time_limit"} and summary["decisions"] >= 1
    assert set(summary["status_share"]) and 0.0 <= summary["order_change_rate"] <= 1.0
    rows = _records(tmp / "test.jsonl")
    assert {"ARENA", "ATLAS", "EMBER", "VANGUARD", "PACT"} <= {r["component"] for r in rows}
    assert all(r["stage"] == "calm" and r["proc"] == "main" for r in rows)
    end = next(r for r in rows if r["event"] == "episode_end")
    assert end["decisions"] == summary["decisions"] and end["tile"] == summary["tile"]
    text = (tmp / "test.log").read_text(encoding="utf-8")
    assert "| VANGUARD    |   time in each status:" in text and "| EMBER       |   burned" in text


def test_a_crash_inside_the_env_is_logged_with_its_traceback(log_dir):
    tmp, cfg = log_dir
    env = _runlog._LoggedEnv(WildfireEnv(map_source="synthetic"), cfg, "03")
    env.reset(seed=1)

    def boom(action):
        raise MemoryError("Unable to allocate 1.28 MiB")

    env.env.step = boom  # stand-in for a worker running out of memory mid-episode
    with pytest.raises(MemoryError):
        env.step(np.zeros(len(ACTION_NVEC), dtype=np.int64))
    crash = next(r for r in _records(tmp / "test.jsonl") if r["event"] == "worker_crash")
    assert crash["level"] == "CRITICAL" and "MemoryError" in crash["traceback"]
    assert crash["tile"] and crash["scenario"]["tile_id"] == crash["tile"]  # enough to replay the scenario


def test_simulator_module_messages_get_their_component_from_the_module_name(log_dir):
    tmp, _ = log_dir
    logging.getLogger("src.env.scenario").warning("no ignition clear of its station")
    logging.getLogger("src.units.pathing").warning("route memo full")
    by_message = {r["message"]: r["component"] for r in _records(tmp / "test.jsonl")}
    assert by_message["no ignition clear of its station"] == "ARENA"
    assert by_message["route memo full"] == "WAYFINDER"
