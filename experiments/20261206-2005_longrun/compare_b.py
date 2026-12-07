"""Long run B close-out (PLAN_LONGRUN §B2 + §D): 60 val-v2 fires, paired 95 % CIs, the Monday rule.

    uv run python experiments/20261206-2005_longrun/compare_b.py [--write]

Every number comes from an existing episodes.csv (all policies are deterministic on the frozen val-v2 fires).
With --write: docs/audit/fine_tuning/B_REPORT.md and <B best val folder>/compare.json (new files).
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
DRV, PPO = EXP / "20261207-0333_longrun_B_driver", EXP / "20261207-0333_longrun_B_ppo"
B84 = next(EXP.glob("*_longrun_B_best84k_val_v2"))
B64 = EXP / "20261207-0903_longrun_B_best_val_v2"
LA_B = next(EXP.glob("*_lookahead_B84k_val_v2"))
U1B_VAL = EXP / "20261206-2215_unitnet_U1b_val_v2"
LA_U1, LA_U1B = EXP / "20261206-2140_lookahead_U1_val_v2", EXP / "20261206-2220_lookahead_U1b_val_v2"
CHECKS = [("ft_64000", "64,000", "rule check 1 (90 active min)", EXP / "20261207-0509_longrun_B_check_1_ft_64000"),
          ("ft_84480", "84,480", "added step (team 09:10)", next(EXP.glob("*_longrun_B_check_added_ft_84480"))),
          ("ft_104960", "104,960", "added step (team 09:10)", next(EXP.glob("*_longrun_B_check_added_ft_104960")))]  # fmt: skip
CANDIDATES = ["LA(B)", "LA(U1b)", "LA(U1)", "B best", "U1b", "U1", "R1"]


def main() -> None:
    pol = {"L1 = LA(R1)": ga.rows(ga.LA_R1, "lookahead"), "LA(B)": ga.rows(LA_B / "episodes.csv", "lookahead"),
           "LA(U1b)": ga.rows(LA_U1B / "episodes.csv", "lookahead"), "LA(U1)": ga.rows(LA_U1 / "episodes.csv", "lookahead"),
           "B best": ga.rows(B84 / "episodes.csv", "Bbest"), "B 64k": ga.rows(B64 / "episodes.csv", "Bbest"),
           "U1b": ga.rows(U1B_VAL / "episodes.csv", "U1b"), "U1": ga.rows(U1B_VAL / "episodes.csv", "U1"),
           "R1": ga.rows(ga.R1_VAL, "R1"), "nearest": ga.rows(ga.BASE, "nearest"),
           "line_ahead": ga.rows(ga.BASE, "line_ahead"), "do_nothing": ga.rows(ga.BASE, "do_nothing")}  # fmt: skip
    fires = list(pol["B best"])
    assert len(fires) == 60 and all(set(v) == set(fires) for v in pol.values()), "fire sets differ"
    ret = {k: np.array([float(v[s]["episode_return"]) for s in fires]) for k, v in pol.items()}
    vs_l1 = {c: ga.ci(ret[c] - ret["L1 = LA(R1)"]) for c in CANDIDATES}
    winners = [c for c in CANDIDATES if vs_l1[c]["lo"] > 0]
    final = max(winners, key=lambda c: ret[c].mean()) if winners else "L1 = LA(R1)"
    pure = max(["B best", "U1b", "U1", "R1"], key=lambda c: ret[c].mean())
    extra = {f"{a} − {b}": ga.ci(ret[a] - ret[b]) for a, b in
             [("B best", "U1b"), ("B best", "U1"), ("B best", "R1"), ("B best", "nearest"), ("LA(B)", "LA(U1b)"),
              ("L1 = LA(R1)", "nearest"), ("L1 = LA(R1)", "line_ahead")]}  # fmt: skip
    state = json.loads((DRV / "state.json").read_text(encoding="utf-8"))
    ref20 = state["ref_20"]
    chk = []
    for name, n, how, folder in CHECKS:
        m = json.loads((folder / "summary.json").read_text(encoding="utf-8"))["policies"]["B"]["return"]
        chk.append(f"| {name} | {n} | {how} | {m:+.4f} | {m - ref20:+.4f} |")
    evals = [json.loads(x) for x in (PPO / "eval.jsonl").read_text(encoding="utf-8").splitlines() if x.strip()]
    ev = "; ".join(f"{e['decisions']:,}: {e['return_mean']:+.3f}" for e in evals)
    means = "\n".join(f"| {k} | {v.mean():+.4f} |" for k, v in sorted(ret.items(), key=lambda kv: -kv[1].mean()))
    rule = "\n".join(f"| {c} | {ga.f(vs_l1[c])} | {'**yes**' if c in winners else 'no'} |" for c in CANDIDATES)
    pr = "\n".join(f"| {k} | {ga.f(v)} |" for k, v in extra.items())
    text = f"""# Long run B: PPO fine-tune of U1b, close-out (2026-12-07)

Rules: `PLAN_LONGRUN_2026-12-06.md` §B2 (committed 61fac8a before the start) and §D (the Monday rule, written before any
of the night's numbers). Val-v2 only; the test set was not run.

## 1. What ran
- Start + anchor U1b; β 0.1 · lr 1e-4 · ent 0.002; learner CUDA (one attempt, no crash, no restart, no NaN); 10 workers;
  seed 1. Folder `{PPO.relative_to(ROOT).as_posix()}`; driver `{DRV.relative_to(ROOT).as_posix()}`.
- A first attempt (03:23) logged the anchor KL as inf (torch underflow with U1b's peaked head); stopped after 2
  iterations, ABANDONED.txt; KL computed from log-probabilities instead (D243, identical wherever finite); restarted 03:33.
- **Ended early:** the laptop went into standby at 06:31 (Kernel-Power 566 / 507) and woke at 09:03; training was frozen
  in between and the driver then applied the 08:40 wall-clock stop. Active training ≈ 2.6 h of the planned 4.75 h;
  last checkpoint ft_104960 (06:09). RAM was at 15.4 / 15.7 GB. Check 2 (due ~06:40) never ran.
- Training's own 12-fire val-v2 eval: {ev} (nearest {evals[0]['baselines']['nearest']:+.3f} on the same fires).

## 2. 20-fire checks (first 20 val-v2 fires) and B best
Reference: U1b on the same 20 fires {ref20:+.4f}.

| checkpoint | decisions | how | 20-fire mean | − U1b |
|---|---|---|---|---|
{chr(10).join(chk)}

The written rule checked only ft_64000. **Added step (not in the written rule, team 09:10):** ft_84480 and ft_104960
got the same 20-fire check; B best = the best of all checked checkpoints on val = **ft_84480**. The 20 selection fires
are inside the 60, so B best's 60-fire mean is slightly optimistic. A lookahead run with ft_64000 that had started
before the added step was stopped part-way (folder marked ABANDONED.txt); ft_64000's 60-fire policy score is kept
below as "B 64k" for information.

## 3. Val-v2, 60 fires (mean return, higher is better)

| policy | mean |
|---|---|
{means}

## 4. The Monday rule (§D): candidate − L1, paired 95 % t-interval over the 60 fires

| candidate | mean (95 % CI), fires better / worse | CI entirely above 0? |
|---|---|---|
{rule}

**Final commander: {final}.** {'No candidate beats L1 with a CI above zero, so L1 stays.' if final.startswith('L1') else ''}
Best pure policy (no lookahead): **{pure}** ({ret[pure].mean():+.4f}). L2–L4 were not scored on the 60 fires (only
their smokes); they are not candidates in this close-out.

## 5. Other paired differences

| pair | mean (95 % CI), fires better / worse |
|---|---|
{pr}

## 6. Reading
PPO from U1b did not move the policy in 2.6 active hours: the 20-fire checks stay within ±0.02 of U1b, the 12-fire
training eval was flat, and on 60 fires B best is within noise of U1b (+0.005, CI −0.083 … +0.092). As the
lookahead's actor + critic, B is worse than U1b (LA(B) − LA(U1b) −0.096, wide CI: a few fires, not a steady shift). The
lookahead (L1) remains the best commander; note that even L1 − nearest (+0.156) has a CI that touches zero on 60 fires.
"""
    print(text)
    if "--write" in sys.argv:
        out = B84 / "compare.json"
        assert not out.exists()
        out.write_text(json.dumps({"means": {k: float(v.mean()) for k, v in ret.items()}, "vs_L1": vs_l1,
                                   "pairs": extra, "final": final, "best_pure": pure}, indent=1), encoding="utf-8")  # fmt: skip
        rep = ROOT / "docs" / "audit" / "fine_tuning" / "B_REPORT.md"
        assert not rep.exists()
        rep.write_text(text, encoding="utf-8")


if __name__ == "__main__":
    main()
