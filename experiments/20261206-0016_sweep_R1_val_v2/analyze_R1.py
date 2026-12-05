"""SWEEP R1: paired differences on the 60 val-v2 fires (mean, 95 % t-interval, by band), positive = first is better.

    cd <repo> && .venv/Scripts/python experiments/20261206-0016_sweep_R1_val_v2/analyze_R1.py
Writes analysis_R1.json next to this file. Uses the pair() of experiments/20261205-1610_phase3_sweep_plan/analyze.py.
"""

import importlib.util
import json
from pathlib import Path

E = Path("experiments")
spec = importlib.util.spec_from_file_location("an", E / "20261205-1610_phase3_sweep_plan" / "analyze.py")
an = importlib.util.module_from_spec(spec)
spec.loader.exec_module(an)
R1 = (E / "20261206-0016_sweep_R1_val_v2" / "episodes.csv", "R1")
LA_R1 = (E / "20261206-0016_sweep_R1_lookahead_val_v2" / "episodes.csv", "lookahead")
CLONE = (E / "20261205-1540_phase3_val_v2_dagger_clones" / "episodes.csv", "fit3_keep4")
BASE = E / "20261205-1300_validation_val_v2_baselines" / "episodes.csv"
NEAREST, LINE, NOTHING = (BASE, "nearest"), (BASE, "line_ahead"), (BASE, "do_nothing")
PPO = (E / "20261205-1300_validation_val_v2_ppo_full_3366240" / "episodes.csv", "ppo_full_3366240")
LA_OLD = (E / "20261205-1359_phase3_lookahead_val_v2" / "episodes.csv", "lookahead")
PAIRS = {
    "R1 vs clone (its start)": (R1, CLONE), "R1 vs nearest": (R1, NEAREST), "R1 vs PPO best": (R1, PPO),
    "R1 vs line_ahead": (R1, LINE), "R1 vs do_nothing": (R1, NOTHING),
    "lookahead(R1) vs nearest": (LA_R1, NEAREST), "lookahead(R1) vs PPO best": (LA_R1, PPO),
    "lookahead(R1) vs line_ahead": (LA_R1, LINE), "lookahead(R1) vs lookahead(full_3366240)": (LA_R1, LA_OLD),
    "lookahead(R1) vs R1": (LA_R1, R1),
}
out = {k: an.pair(str(a[0]), a[1], str(b[0]), b[1]) for k, (a, b) in PAIRS.items()}
Path(__file__).with_name("analysis_R1.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
for k, r in out.items():
    d = r["a_minus_b"]
    line = "  ".join(f"{band} {v['mean']:+.3f} ({v['lo']:+.3f}…{v['hi']:+.3f}) {v.get('better','')}/{v.get('worse','')}"
                     for band, v in d.items() if isinstance(v, dict) and "mean" in v)
    print(f"{k:44s} a {r['a_mean']:+.3f} b {r['b_mean']:+.3f} | {line}")
