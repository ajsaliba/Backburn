"""Evaluation harness basics (src/eval/run_set.py) — no experiment folders are written here."""

import subprocess
import sys

import numpy as np

from src.config import ROOT
from src.eval.run_set import all_policies, bootstrap_ci


def test_bootstrap_ci_brackets_the_mean_and_collapses_for_constant_data():
    mean, lo, hi = bootstrap_ci(np.array([1.0, 2.0, 3.0, 4.0, 10.0]))
    assert lo <= mean <= hi and mean == 4.0
    assert bootstrap_ci(np.full(10, 7.0)) == (7.0, 7.0, 7.0)


def test_baselines_are_registered():
    assert {"do_nothing", "random", "nearest"} <= set(all_policies())


def test_the_test_set_needs_final():
    out = subprocess.run([sys.executable, "-m", "src.eval.run_set", "--set", "test"], cwd=ROOT,
                         capture_output=True, text=True, timeout=120)  # fmt: skip
    assert out.returncode != 0 and "--final" in out.stderr
