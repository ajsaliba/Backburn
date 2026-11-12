"""Evaluation harness basics (src/eval/run_set.py) — no experiment folders are written here."""

import subprocess
import sys

import numpy as np

from src.config import ROOT
from src.eval.run_set import bootstrap_ci
from src.policies import policy_names


def test_bootstrap_ci_brackets_the_mean_and_collapses_for_constant_data():
    mean, lo, hi = bootstrap_ci(np.array([1.0, 2.0, 3.0, 4.0, 10.0]))
    assert lo <= mean <= hi and mean == 4.0
    assert bootstrap_ci(np.full(10, 7.0)) == (7.0, 7.0, 7.0)


def test_baselines_are_registered():
    assert {"do_nothing", "random", "nearest"} <= set(policy_names())


def test_the_test_set_needs_final():
    out = subprocess.run([sys.executable, "-m", "src.eval.run_set", "--set", "test"], cwd=ROOT,
                         capture_output=True, text=True, timeout=120)  # fmt: skip
    assert out.returncode != 0 and "--final" in out.stderr


def test_summary_reports_each_tile_split_and_tile_separately():
    """Review 2026-10-15 (claim 8): held-out and training-tile scenarios, and each region, get their own CI."""
    from src.eval.run_set import SUMMARY_METRICS, summarize

    def row(tile, split, value):
        return {"policy": "p", "tile": tile, "tile_split": split, **{m: value for m in SUMMARY_METRICS}}

    rows = [row("bentael_01", "val", 10.0), row("bentael_01", "val", 20.0), row("chouf_01", "train", 100.0)]
    by_group = {e["group"]: e for e in summarize(rows, ["p"])}
    assert set(by_group) == {"all", "split:train", "split:val", "tile:bentael_01", "tile:chouf_01"}
    assert by_group["split:val"]["value_lost"] == 15.0 and by_group["split:val"]["n"] == 2
    assert by_group["all"]["n"] == 3


def test_paired_differences_are_per_scenario_against_the_first_policy():
    """A policy that saves 10 value units on every scenario is better in 100 % of them, whatever the spread."""
    from src.eval.run_set import SUMMARY_METRICS, paired_differences

    rows = []
    for i, base in enumerate([5.0, 50.0, 5000.0]):  # very different scenarios
        rows.append({"policy": "ref", "scenario": f"s{i}", **{m: base for m in SUMMARY_METRICS}})
        rows.append({"policy": "p", "scenario": f"s{i}", **{m: base - 10.0 for m in SUMMARY_METRICS}})
    value = next(d for d in paired_differences(rows, ["ref", "p"]) if d["metric"] == "value_lost")
    assert value["mean_diff"] == -10.0 and value["lo"] == value["hi"] == -10.0
    assert value["share_better"] == 1.0


def test_config_overrides_for_sensitivity_runs_are_parsed_as_nested_yaml():
    from src.eval.run_set import parse_overrides

    got = parse_overrides(["fire.wet.duration_min=15", "fire.wet.extinguish_L={grass: 1050, forest: 1400}"])
    assert got == {"fire": {"wet": {"duration_min": 15, "extinguish_L": {"grass": 1050, "forest": 1400}}}}
