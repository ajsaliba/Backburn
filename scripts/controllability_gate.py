"""Controllability gate (Batch 1 Step 4, HANDOFF_2026-11-08 §5): can a good rule tactic hold medium fires with this fleet?

    uv run python scripts/controllability_gate.py [--workers 8] [--from-run experiments/<stamp>_eval_val_gate]
        [--config units.handcrew.crew_size=5 ...]   # sensitivity: config overrides, recorded in the run folder

Plays do-nothing, nearest and line_ahead on the 60 frozen val scenarios (never the test set), picks the 30 MEDIUM ones
with do-nothing only (`configs/baselines.yaml` evaluation.medium: fires that go out alone are left out, the rest ranked
by do-nothing difficulty, middle 30), and reports per policy on them: containment rate, escape rate, burned ha, crews
caught (mean [95 % CI]). Verdict: line_ahead must contain 40–95 % of the medium fires (handoff); outside that range the
team stops and decides. Report only: nothing is tuned here. Writes gate.md + gate.csv into the run folder.
"""

from __future__ import annotations

import argparse
import csv
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.config import ROOT  # noqa: E402
from src.eval.run_set import bootstrap_ci, contained_rule, evaluate  # noqa: E402

POLICIES = ["do_nothing", "nearest", "line_ahead"]
GATE = (0.40, 0.95)  # handoff 2026-11-08 Step 4: < 40 % too hard, > 95 % too easy (team numbers)


def medium_scenarios(rows: list[dict], n: int) -> list[str]:
    """The middle n scenarios by do-nothing difficulty (escape ranks above any non-escape, earlier escape harder;
    otherwise burned ha). Fires that go out alone under do-nothing are left out."""
    nothing = [r for r in rows if r["policy"] == "do_nothing" and not _true(r["fire_out"])]

    def difficulty(r: dict) -> tuple:
        if _true(r["escaped"]):
            return (1, -float(r["minutes"]))
        return (0, float(r["burned_ha"]))

    ordered = sorted(nothing, key=difficulty)
    start = max((len(ordered) - n) // 2, 0)
    return [r["scenario"] for r in ordered[start : start + n]]


def _true(value) -> bool:
    return value is True or str(value) == "True"


def gate_table(rows: list[dict], scenarios: list[str]) -> list[dict]:
    """Per policy on the chosen scenarios: means with 95 % bootstrap CIs."""
    out = []
    for policy in POLICIES:
        sub = [r for r in rows if r["policy"] == policy and r["scenario"] in scenarios]
        entry = {"policy": policy, "n": len(sub)}
        for metric in ("contained", "escaped", "fire_out", "burned_ha", "crews_caught"):
            values = np.array([float(_true(r[metric])) if metric in ("contained", "escaped", "fire_out")
                               else float(r[metric]) for r in sub])  # fmt: skip
            mean, lo, hi = bootstrap_ci(values)
            entry.update({metric: mean, f"{metric}_lo": lo, f"{metric}_hi": hi})
        out.append(entry)
    return out


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--workers", type=int, default=8)
    parser.add_argument(
        "--from-run", type=Path, help="reuse episodes.csv of an earlier val run with these policies"
    )
    parser.add_argument("--config", action="append", default=[], metavar="KEY=VALUE",
                        help="config override for a sensitivity gate (e.g. units.handcrew.crew_size=12)")  # fmt: skip
    args = parser.parse_args()
    if args.from_run:
        run_dir = args.from_run
        with open(run_dir / "episodes.csv", encoding="utf-8") as fh:
            rows = list(csv.DictReader(fh))
    else:
        _, _, run_dir = evaluate("val", POLICIES, overrides=args.config, workers=args.workers, label="gate")
        with open(run_dir / "episodes.csv", encoding="utf-8") as fh:
            rows = list(csv.DictReader(fh))
    rule = contained_rule()
    scenarios = medium_scenarios(rows, rule["medium"]["n"])
    table = gate_table(rows, scenarios)
    rate = next(e["contained"] for e in table if e["policy"] == "line_ahead")
    if rate < GATE[0]:
        verdict = f"STOP: line_ahead contains {rate:.0%} < {GATE[0]:.0%} of medium fires (too hard)"
    elif rate > GATE[1]:
        verdict = f"STOP: line_ahead contains {rate:.0%} > {GATE[1]:.0%} of medium fires (too easy)"
    else:
        verdict = f"PASS: line_ahead contains {rate:.0%} of medium fires (gate {GATE[0]:.0%}–{GATE[1]:.0%})"
    with open(run_dir / "gate.csv", "w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(table[0]))
        writer.writeheader()
        writer.writerows(table)
    lines = [
        f"# Controllability gate — {run_dir.name}",
        "",
        f"Medium scenarios (n = {len(scenarios)}, chosen with do-nothing only): {', '.join(scenarios)}",
        f"Contained = not escaped and ≤ {rule['contained_growth_ha']} ha growth in the last hour (or out).",
        "",
        "| Policy | n | Contained | Escaped | Fires out | Burned ha | Crews caught |",
        "|---|---|---|---|---|---|---|",
    ]
    for e in table:
        lines.append(
            f"| {e['policy']} | {e['n']} | {e['contained']:.0%} [{e['contained_lo']:.0%}, {e['contained_hi']:.0%}] | "
            f"{e['escaped']:.0%} | {e['fire_out']:.0%} | {e['burned_ha']:.1f} [{e['burned_ha_lo']:.1f}, "
            f"{e['burned_ha_hi']:.1f}] | {e['crews_caught']:.2f} per episode |"
        )
    lines += ["", f"**{verdict}**", ""]
    (run_dir / "gate.md").write_text("\n".join(lines), encoding="utf-8")
    print("\n".join(lines))
    print(f"results in {run_dir.relative_to(ROOT) if run_dir.is_absolute() else run_dir}")


if __name__ == "__main__":  # needed on Windows: the worker processes re-import this file
    main()
