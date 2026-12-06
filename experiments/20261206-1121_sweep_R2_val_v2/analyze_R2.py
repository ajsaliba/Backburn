"""SWEEP R2: paired differences on the 60 val-v2 fires (mean, 95 % t-interval, by band), positive = first is better.

    cd <repo> && .venv/Scripts/python experiments/<stamp>_sweep_R2_val_v2/analyze_R2.py
Writes analysis_R2.json next to this file. Uses the pair() of experiments/20261205-1610_phase3_sweep_plan/analyze.py.
"""

import importlib.util
import json
from pathlib import Path

E = Path("experiments")
HERE = Path(__file__).parent
spec = importlib.util.spec_from_file_location("an", E / "20261205-1610_phase3_sweep_plan" / "analyze.py")
an = importlib.util.module_from_spec(spec)
spec.loader.exec_module(an)
LA_DIR = next(E.glob(HERE.name.split("_sweep_")[0] + "_sweep_R2_lookahead_val_v2"))
R2 = (HERE / "episodes.csv", "R2")
LA_R2 = (LA_DIR / "episodes.csv", "lookahead")
BASE = E / "20261205-1300_validation_val_v2_baselines" / "episodes.csv"
NEAREST, LINE, NOTHING = (BASE, "nearest"), (BASE, "line_ahead"), (BASE, "do_nothing")
PPO = (E / "20261205-1300_validation_val_v2_ppo_full_3366240" / "episodes.csv", "ppo_full_3366240")
R1 = (E / "20261206-0016_sweep_R1_val_v2" / "episodes.csv", "R1")
LA_R1 = (E / "20261206-0016_sweep_R1_lookahead_val_v2" / "episodes.csv", "lookahead")
LA_OLD = (E / "20261205-1359_phase3_lookahead_val_v2" / "episodes.csv", "lookahead")
PAIRS = {
    "R2 vs PPO best (its start)": (R2, PPO), "R2 vs nearest": (R2, NEAREST), "R2 vs R1": (R2, R1),
    "R2 vs line_ahead": (R2, LINE), "R2 vs do_nothing": (R2, NOTHING),
    "lookahead(R2) vs nearest": (LA_R2, NEAREST), "lookahead(R2) vs PPO best": (LA_R2, PPO),
    "lookahead(R2) vs lookahead(R1)": (LA_R2, LA_R1), "lookahead(R2) vs line_ahead": (LA_R2, LINE),
    "lookahead(R2) vs lookahead(full_3366240)": (LA_R2, LA_OLD), "lookahead(R2) vs R2": (LA_R2, R2),
}
out = {k: an.pair(str(a[0]), a[1], str(b[0]), b[1]) for k, (a, b) in PAIRS.items()}
HERE.joinpath("analysis_R2.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
for k, r in out.items():
    d = r["a_minus_b"]
    line = "  ".join(f"{band} {v['mean']:+.3f} ({v['lo']:+.3f}…{v['hi']:+.3f}) {v.get('better','')}/{v.get('worse','')}"
                     for band, v in d.items() if isinstance(v, dict) and "mean" in v)
    print(f"{k:44s} a {r['a_mean']:+.3f} b {r['b_mean']:+.3f} | {line}")
