"""Long run A2 (team 2026-12-06): U1b vs U1, R1, nearest (policies alone) and LA(U1b) vs LA(U1) vs L1, 60 val-v2 fires.

    uv run python experiments/20261206-2005_longrun/compare_u1b.py [--write]

Paired 95 % t-intervals over the fires (same as gate_a.py). Prints the tables; with --write also writes
docs/audit/fine_tuning/U1B.md (once, at the end) and <U1b val folder>/compare.json.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import gate_a as ga  # noqa: E402  (rows, ci, f, reference paths)

ROOT, EXP = ga.ROOT, ga.ROOT / "experiments"
U1_IMIT, U1B_IMIT = EXP / "20261206-2007_unitnet_imitation", EXP / "20261206-2145_unitnet_U1b_imitation"
U1B_VAL = EXP / "20261206-2215_unitnet_U1b_val_v2"
LA_U1, LA_U1B = EXP / "20261206-2140_lookahead_U1_val_v2", EXP / "20261206-2220_lookahead_U1b_val_v2"


def main() -> None:
    write = "--write" in sys.argv
    pol = {"U1b": ga.rows(U1B_VAL / "episodes.csv", "U1b"), "U1": ga.rows(U1B_VAL / "episodes.csv", "U1"),
           "R1": ga.rows(ga.R1_VAL, "R1"), "nearest": ga.rows(ga.BASE, "nearest"),
           "L1 = LA(R1)": ga.rows(ga.LA_R1, "lookahead"), "LA(U1)": ga.rows(LA_U1 / "episodes.csv", "lookahead")}  # fmt: skip
    if (LA_U1B / "episodes.csv").exists():
        pol["LA(U1b)"] = ga.rows(LA_U1B / "episodes.csv", "lookahead")
    fires = list(pol["U1b"])
    assert all(set(v) == set(fires) for v in pol.values()), "fire sets differ"
    ret = {k: np.array([float(v[s]["episode_return"]) for s in fires]) for k, v in pol.items()}
    pairs = [("U1b", "U1"), ("U1b", "R1"), ("U1b", "nearest"), ("U1", "nearest"), ("LA(U1)", "L1 = LA(R1)")]
    if "LA(U1b)" in ret:
        pairs += [("LA(U1b)", "L1 = LA(R1)"), ("LA(U1b)", "LA(U1)")]
    res = {f"{a} − {b}": ga.ci(ret[a] - ret[b]) for a, b in pairs}
    m_new = json.loads((U1B_IMIT / "metrics.json").read_text(encoding="utf-8"))
    m_old = json.loads((U1_IMIT / "metrics.json").read_text(encoding="utf-8"))
    hist = json.loads((U1B_IMIT / "history.json").read_text(encoding="utf-8"))["history"]

    held = ["| policy | labels | sector acc. | move recall | whole action | CE |", "|---|---|---|---|---|---|"]
    for name, m in (("R1", m_old["baselines"]["R1"]), (f"U1 (epoch {m_old['best_epoch']}, by held CE)", m_old["held"]),
                    (f"**U1b (epoch {m_new['best_epoch']}, by move recall)**", m_new["held"])):  # fmt: skip
        for s, lab in (("dagger_nearest", "nearest"), ("lei_lookahead", "lookahead")):
            x = m[s]
            held.append(f"| {name} | {lab} | {x['sector_acc']:.3f} | {x['move_recall']:.3f} | {x['whole_action']:.3f} | {x['ce']:.2f} |")
    ep = ["| epoch | pooled move recall | nearest: move recall / whole | lookahead: move recall / whole | held CE |",
          "|---|---|---|---|---|"]
    for r in hist:
        d, e = r["held"]["dagger_nearest"], r["held"]["lei_lookahead"]
        ep.append(f"| {r['epoch']}{' (kept)' if r['epoch'] == m_new['best_epoch'] else ''} | {r['held']['move_recall_pooled']:.3f} | "
                  f"{d['move_recall']:.3f} / {d['whole_action']:.3f} | {e['move_recall']:.3f} / {e['whole_action']:.3f} | {r['held']['ce_all']:.2f} |")
    means = "\n".join(f"| {k} | {v.mean():.4f} |" for k, v in ret.items())
    pr = "\n".join(f"| {k} | {ga.f(v)} |" for k, v in res.items())
    better = "U1b" if ret["U1b"].mean() > ret["U1"].mean() else "U1"
    cc = m_new["class_counts"]
    text = f"""# U1b: unit-centric actor, imitation with moves up-weighted (2026-12-06)

Rule (PLAN_LONGRUN §A2, committed 3209a46 before training): moves and stays of each present unit's sector carry
equal total weight (training rows: {cc['stays']:,} stays, {cc['moves']:,} moves → w_stay {cc['w_stay']}, w_move {cc['w_move']});
epoch = highest pooled held-out move recall. Same network, start (R1 + a fresh head, seed 1), data and held-out rows as U1.
Model: `{U1B_IMIT.relative_to(ROOT).as_posix()}/model.zip` (read-only). GPU ({m_new['device']}), ~1.3 min per epoch.

## 1. Held-out imitation metrics

{chr(10).join(held)}

{chr(10).join(ep)}

## 2. Val-v2, 60 fires

| policy | mean return |
|---|---|
{means}

Paired differences (mean, 95 % CI, fires better / worse):

| pair | all fires |
|---|---|
{pr}

**Higher val-v2 of U1 / U1b: {better}** ({ret['U1b'].mean():.4f} vs {ret['U1'].mean():.4f}); B starts from it after the human "go".
"""
    print(text)
    if write:
        (U1B_VAL / "compare.json").write_text(json.dumps({"means": {k: float(v.mean()) for k, v in ret.items()},
                                                          "pairs": res, "start_for_B": better}, indent=1), encoding="utf-8")  # fmt: skip
        (ROOT / "docs" / "audit" / "fine_tuning" / "U1B.md").write_text(text, encoding="utf-8")


if __name__ == "__main__":
    main()
