"""GATE A (team 2026-12-06): held-out sector accuracy ≥ 70 % AND val-v2 mean ≥ R1's policy (−1.202).

    uv run python experiments/20261206-2005_longrun/gate_a.py <imitation folder> <val folder>

Writes <val folder>/gate_a.json and docs/audit/fine_tuning/GATE_A.md (paired 95 % t-intervals over the 60 fires).
"""

from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

import numpy as np
from scipy import stats

ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / "experiments" / "20261205-1300_validation_val_v2_baselines" / "episodes.csv"
R1_VAL = ROOT / "experiments" / "20261206-0016_sweep_R1_val_v2" / "episodes.csv"
LA_R1 = ROOT / "experiments" / "20261206-0016_sweep_R1_lookahead_val_v2" / "episodes.csv"
R1_MEAN, SECTOR_MIN = -1.202, 0.70


def rows(path: Path, policy: str) -> dict:
    with open(path, encoding="utf-8") as fh:
        return {r["scenario"]: r for r in csv.DictReader(fh) if r["policy"] == policy}


def ci(diff: np.ndarray) -> dict:
    n, m = len(diff), float(diff.mean())
    half = float(stats.t.ppf(0.975, n - 1) * diff.std(ddof=1) / np.sqrt(n))
    return {"n": n, "mean": m, "lo": m - half, "hi": m + half, "better": int((diff > 1e-9).sum()),
            "worse": int((diff < -1e-9).sum())}  # fmt: skip


def f(c: dict) -> str:
    return f"{c['mean']:+.3f} ({c['lo']:+.3f} … {c['hi']:+.3f}), better on {c['better']}, worse on {c['worse']}"


def main() -> None:
    imit, val = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve()
    met = json.loads((imit / "metrics.json").read_text(encoding="utf-8"))
    hist = json.loads((imit / "history.json").read_text(encoding="utf-8"))
    pol = {"U1": rows(val / "episodes.csv", "U1"), "R1 (re-scored)": rows(val / "episodes.csv", "R1"),
           "R1 (sweep)": rows(R1_VAL, "R1"), "nearest": rows(BASE, "nearest"), "line_ahead": rows(BASE, "line_ahead"),
           "do_nothing": rows(BASE, "do_nothing"), "L1 = lookahead(R1)": rows(LA_R1, "lookahead")}  # fmt: skip
    fires = list(pol["U1"])
    ret = {k: np.array([float(v[s]["episode_return"]) for s in fires]) for k, v in pol.items()}
    band = np.array([pol["U1"][s]["stage_bin"] for s in fires])
    drift = float(np.abs(ret["R1 (re-scored)"] - ret["R1 (sweep)"]).max())
    pairs = {}
    for b in ("R1 (re-scored)", "nearest", "line_ahead", "L1 = lookahead(R1)"):
        d = ret["U1"] - ret[b]
        pairs[f"U1 − {b}"] = {"all": ci(d), **{x: ci(d[band == x]) for x in ("calm", "windy", "full") if (band == x).sum() > 1}}
    held = met["held"]
    sector = held["dagger_nearest"]["sector_acc"]
    mean_u = float(ret["U1"].mean())
    passed = sector >= SECTOR_MIN and mean_u >= R1_MEAN
    gate = {"sector_acc_nearest_held": sector, "sector_acc_lookahead_held": held["lei_lookahead"]["sector_acc"],
            "val_v2_mean_U1": mean_u, "R1_reference": R1_MEAN, "passed": passed, "R1_reproduction_max_abs_diff": drift,
            "decision": "B: PPO fine-tune of the new network" if passed else "B: extend R1 from its last checkpoint"}  # fmt: skip
    (val / "gate_a.json").write_text(json.dumps({"gate": gate, "pairs": pairs}, indent=1), encoding="utf-8")

    base = met["baselines"]
    alone = "DAgger clone fit3_keep4 (keep bonus 0 = network alone)"
    clone = "DAgger clone fit3_keep4 (keep bonus on)"
    tab = ["| policy | set | CE | sector acc. | move recall | whole action |", "|---|---|---|---|---|---|"]
    for name, m in (("**U1 (new, best epoch " + str(met["best_epoch"]) + ")**", held), ("R1", base["R1"]),
                    ("DAgger clone, keep bonus on", base[clone]), ("DAgger clone, bonus 0 (old network alone)", base[alone])):
        for s, lab in (("dagger_nearest", "nearest labels"), ("lei_lookahead", "lookahead labels")):
            x = m[s]
            tab.append(f"| {name} | {lab} ({x['rows']} rows) | {x['ce']:.2f} | {x['sector_acc']:.3f} | "
                       f"{x['move_recall']:.3f} | {x['whole_action']:.3f} |")
    ep = ["| epoch | train CE | held CE (all) | nearest: sector / move recall / whole | lookahead: sector / move recall / whole |",
          "|---|---|---|---|---|"]
    for r in hist["history"][1:]:
        d, e = r["held"]["dagger_nearest"], r["held"]["lei_lookahead"]
        ep.append(f"| {r['epoch']}{' (kept)' if r['epoch'] == met['best_epoch'] else ''} | {r['train_ce']:.2f} | "
                  f"{r['held']['ce_all']:.2f} | {d['sector_acc']:.3f} / {d['move_recall']:.3f} / {d['whole_action']:.3f} | "
                  f"{e['sector_acc']:.3f} / {e['move_recall']:.3f} / {e['whole_action']:.3f} |")
    means = "\n".join(f"| {k} | {v.mean():.4f} |" for k, v in ret.items() if k != "R1 (sweep)")
    pr = "\n".join(f"| {k} | {f(v['all'])} | " + " | ".join(f"{v[b]['mean']:+.3f} ({v[b]['lo']:+.3f} … {v[b]['hi']:+.3f})"
                                                           for b in ("calm", "windy", "full")) + " |" for k, v in pairs.items())  # fmt: skip
    chk = met["dagger_check"]["episode_check"]
    text = f"""# GATE A: unit-centric actor by imitation (2026-12-06)

**Result: {'PASSED' if passed else 'FAILED'}.** Rule (PLAN_LONGRUN §A): held-out sector accuracy ≥ 70 % AND val-v2 mean ≥
R1's policy (−1.202). Sector accuracy {sector:.3f} (nearest's held-out labels) {'≥' if sector >= SECTOR_MIN else '<'} 0.70;
val-v2 mean **{mean_u:.4f}** {'≥' if mean_u >= R1_MEAN else '<'} −1.202. Next (B, after the human "go"): {gate['decision']}.

Model: `{imit.relative_to(ROOT).as_posix()}/model.zip` (`_UnitPolicy`, D241; R1's critic unchanged), imitation only on the GPU
({met['device']}), {met['train_rows']} training rows, best held-out epoch {met['best_epoch']}. Val: `{val.relative_to(ROOT).as_posix()}`.
R1 re-scored in the same run reproduces its sweep returns (max |diff| {drift:.3g}).

## 1. Held-out imitation metrics
Sector accuracy = argmax sector equals the label, present units; move recall = the same, only where the label moves the
unit to another sector; whole action = all 26 parts equal. Held-out rows: DAgger's own held-out teacher episodes
(re-found from the rows: {chk[0]['episodes_found']} / {chk[0]['episodes_logged']} calm and {chk[1]['episodes_found']} / {chk[1]['episodes_logged']}
windy episode starts were detected, so {sum(c['held_rows'] for c in chk)} rows are held where the clone's fit held 2,305: a few
rows the old clone trained on, none the new network trained on) and every 10th PPO-LEI round-1 episode.

{chr(10).join(tab)}

**Reading:** the teacher keeps a unit's sector ~87 % of the time, so sector accuracy mostly measures "stays put" (the
untrained head already scored 0.87). The "55 %" reference is the old network without its keep bonus (0.47 here).
Move recall is the informative number.

Epochs (Adam 1e-3, batch 256, early stop after 3 epochs without a better held-out CE):

{chr(10).join(ep)}

The fit was unstable: the lookahead-label CE jumps between epochs (those labels mix four candidates, incl. sampled
PPO orders), and the combined held-out CE chose epoch {met['best_epoch']} although later epochs followed nearest's moves better.
The selection rule was fixed before training and was not changed after seeing val.

## 2. Val-v2, 60 fires (policy alone, deterministic)

| policy | mean return |
|---|---|
{means}

Paired differences (mean, 95 % CI, fires better / worse; then calm / windy / full):

| pair | all fires | calm | windy | full |
|---|---|---|---|---|
{pr}
"""
    (ROOT / "docs" / "audit" / "fine_tuning" / "GATE_A.md").write_text(text, encoding="utf-8")
    print(json.dumps(gate, indent=1))


if __name__ == "__main__":
    main()
